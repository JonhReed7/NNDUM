from typing import Annotated

import aiohttp
import asyncio
import hashlib
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from uuid import uuid4
import jwt
from jwt import PyJWKClient
from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.core.security import (
    create_access_token,
    generate_github_oauth_redirect_uri,
    generate_google_oauth_redirect_uri,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.password_reset_model import PasswordReset
from app.models.refresh_token_model import RefreshToken
from app.models.user_model import User
from app.schemas.user_schemas import TokenResponse, UserLogin, UserRead, UserRegister, RefreshTokenRequest, PasswordResetRequest, PasswordResetConfirm
from app.services.refresh_tokens import issue_refresh_token, rotate_refresh_token, revoke_refresh_token
from app.schemas.profile_schemas import ProfileRead, ProfileUpdate

user_router = APIRouter(prefix="/auth", tags=["Auth"])
profile_router = APIRouter(prefix="/users", tags=["Users"])


@profile_router.get("/me", response_model=ProfileRead)
async def get_my_profile(user: User = Depends(get_current_user)):
    return user


@profile_router.patch("/me", response_model=ProfileRead)
async def update_my_profile(
    payload: ProfileUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    user.first_name = payload.first_name.strip()
    await db.flush()
    return user


class OAuthUrlResponse(BaseModel):
    url: str


def _split_full_name(full_name: str | None) -> tuple[str | None, str | None]:
    if not full_name or not full_name.strip():
        return None, None
    parts = full_name.strip().split(" ", 1)
    first_name = parts[0] if parts[0] else None
    last_name = parts[1] if len(parts) > 1 and parts[1] else None
    return first_name, last_name


async def _resolve_github_email(
    session: aiohttp.ClientSession,
    user_data: dict,
    api_headers: dict,
) -> str | None:
    email = user_data.get("email")
    if email:
        return email.lower()

    async with session.get("https://api.github.com/user/emails", headers=api_headers) as resp:
        if resp.status != 200:
            return None
        emails = await resp.json()
        if not isinstance(emails, list):
            return None

        for item in emails:
            if item.get("primary") and item.get("verified") and item.get("email"):
                return item["email"].lower()
        for item in emails:
            if item.get("verified") and item.get("email"):
                return item["email"].lower()
    return None


@user_router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    normalized_email = str(payload.email).lower()
    existing_user = await db.scalar(select(User).where(User.email == normalized_email))
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists",
        )

    user = User(
        email=normalized_email,
        hashed_password=hash_password(payload.password),
        first_name=payload.first_name,
        last_name=payload.last_name,
        username=payload.username,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(user)
    return TokenResponse(
        access_token=access_token,
        refresh_token=await issue_refresh_token(db, user.id),
        token_type="bearer",
        user=UserRead.model_validate(user),
    )


@user_router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
async def login_user(payload: UserLogin, db: AsyncSession = Depends(get_db)):
    normalized_email = str(payload.email).lower()
    user = await db.scalar(select(User).where(User.email == normalized_email))

    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    access_token = create_access_token(user)
    return TokenResponse(
        access_token=access_token,
        refresh_token=await issue_refresh_token(db, user.id),
        token_type="bearer",
        user=UserRead.model_validate(user),
    )


@user_router.get("/google/url", response_model=OAuthUrlResponse)
async def get_google_oauth_redirect_uri():
    uri = generate_google_oauth_redirect_uri()
    return OAuthUrlResponse(url=uri)


@user_router.post("/google/callback", response_model=TokenResponse)
async def handle_google_oauth_code(
    code: Annotated[str, Body(embed=True)],
    db: AsyncSession = Depends(get_db),
):
    google_token_url = "https://oauth2.googleapis.com/token"
    redirect_uri = getattr(
        settings, "GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google"
    )

    async with aiohttp.ClientSession() as session:
        async with session.post(
            url=google_token_url,
            data={
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                "code": code,
            },
        ) as response:
            res = await response.json()
            id_token = res.get("id_token")
            if not id_token:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=res.get("error_description", "Failed to exchange Google OAuth code"),
                )

    try:
        signing_key = await asyncio.to_thread(
            PyJWKClient("https://www.googleapis.com/oauth2/v3/certs").get_signing_key_from_jwt,
            id_token,
        )
        user_data = jwt.decode(
            id_token, signing_key.key, algorithms=["RS256"],
            audience=settings.GOOGLE_CLIENT_ID,
            issuer=["https://accounts.google.com", "accounts.google.com"],
        )
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Google identity token")
    if not user_data.get("email_verified"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google email is not verified")
    email = (user_data.get("email") or "").lower()
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google account does not provide an email",
        )

    first_name, last_name = _split_full_name(user_data.get("name"))
    user = await db.scalar(select(User).where(User.email == email))

    if user is None:
        base_username = email.split("@", 1)[0]
        user = User(
            email=email,
            username=base_username,
            first_name=first_name,
            last_name=last_name,
            hashed_password=None,
        )
        db.add(user)
    else:
        if first_name and not user.first_name:
            user.first_name = first_name
        if last_name and not user.last_name:
            user.last_name = last_name

    await db.commit()
    await db.refresh(user)

    jwt_token = create_access_token(user)
    return TokenResponse(
        access_token=jwt_token,
        refresh_token=await issue_refresh_token(db, user.id),
        token_type="bearer",
        user=UserRead.model_validate(user),
    )


@user_router.get("/github/url", response_model=OAuthUrlResponse)
async def get_github_oauth_redirect_uri():
    uri = generate_github_oauth_redirect_uri()
    return OAuthUrlResponse(url=uri)


@user_router.post("/github/callback", response_model=TokenResponse)
async def handle_github_oauth_code(
    code: Annotated[str, Body(embed=True)],
    db: AsyncSession = Depends(get_db),
):
    token_url = "https://github.com/login/oauth/access_token"
    user_url = "https://api.github.com/user"
    redirect_uri = getattr(
        settings, "GITHUB_REDIRECT_URI", "http://localhost:8000/auth/github"
    )

    async with aiohttp.ClientSession() as session:
        token_payload = {
            "client_id": settings.GITHUB_CLIENT_ID,
            "client_secret": settings.GITHUB_CLIENT_SECRET,
            "code": code,
            "redirect_uri": redirect_uri,
        }
        token_headers = {"Accept": "application/json"}

        async with session.post(token_url, json=token_payload, headers=token_headers) as resp:
            token_data = await resp.json()
            access_token = token_data.get("access_token")
            if not access_token:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=token_data.get("error_description", "Invalid authorization code"),
                )

        api_headers = {
            "Authorization": f"Bearer {access_token}",
            "User-Agent": "DevPulse-Backend",
            "Accept": "application/vnd.github+json",
        }

        async with session.get(user_url, headers=api_headers) as resp:
            if resp.status != 200:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Failed to fetch user profile from GitHub",
                )
            user_data = await resp.json()

        email = await _resolve_github_email(session, user_data, api_headers)

    login = user_data.get("login")
    if not email and not login:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to identify GitHub user",
        )

    first_name, last_name = _split_full_name(user_data.get("name"))

    user = None
    if email:
        user = await db.scalar(select(User).where(User.email == email))

    if user is None:
        user = User(
            email=email,
            username=login,
            first_name=first_name,
            last_name=last_name,
            github_access_token=access_token,
            hashed_password=None,
        )
        db.add(user)
    else:
        user.github_access_token = access_token
        if login and not user.username:
            user.username = login
        if email and not user.email:
            user.email = email
        if first_name and not user.first_name:
            user.first_name = first_name
        if last_name and not user.last_name:
            user.last_name = last_name

    await db.commit()
    await db.refresh(user)

    jwt_token = create_access_token(user)
    return TokenResponse(
        access_token=jwt_token,
        refresh_token=await issue_refresh_token(db, user.id),
        token_type="bearer",
        user=UserRead.model_validate(user),
    )


@user_router.post("/refresh", response_model=TokenResponse)
async def refresh_session(payload: RefreshTokenRequest, db: AsyncSession = Depends(get_db)):
    rotated = await rotate_refresh_token(db, payload.refresh_token)
    if rotated is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    user, refresh_token = rotated
    return TokenResponse(
        access_token=create_access_token(user), refresh_token=refresh_token,
        user=UserRead.model_validate(user),
    )


@user_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout_session(
    payload: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await revoke_refresh_token(db, payload.refresh_token, user.id)


def _send_reset_email(recipient: str, token: str) -> None:
    message = EmailMessage()
    message["Subject"] = "Восстановление пароля DevPulse"
    message["From"] = settings.SMTP_FROM
    message["To"] = recipient
    message.set_content(f"Для смены пароля откройте {settings.PASSWORD_RESET_URL}?token={token}\nСсылка действует 30 минут.")
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
        smtp.starttls()
        if settings.SMTP_USERNAME:
            smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD or "")
        smtp.send_message(message)


@user_router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
async def request_password_reset(payload: PasswordResetRequest, db: AsyncSession = Depends(get_db)):
    if not settings.SMTP_HOST or not settings.SMTP_FROM or not settings.PASSWORD_RESET_URL:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Password recovery is not configured")
    user = await db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if user and user.hashed_password:
        raw = secrets.token_urlsafe(48)
        record = PasswordReset(
            id=str(uuid4()), user_id=user.id, token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        )
        db.add(record)
        await db.flush()
        try:
            await asyncio.to_thread(_send_reset_email, user.email, raw)
        except (OSError, smtplib.SMTPException):
            await db.delete(record)
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Mail service is unavailable")
    return {"message": "Если аккаунт существует, письмо отправлено"}


@user_router.post("/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_password_reset(payload: PasswordResetConfirm, db: AsyncSession = Depends(get_db)):
    digest = hashlib.sha256(payload.token.encode()).hexdigest()
    record = await db.scalar(select(PasswordReset).where(PasswordReset.token_hash == digest).with_for_update())
    now = datetime.now(timezone.utc)
    if record is None or record.used_at is not None or record.expires_at <= now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset token")
    user = await db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid reset token")
    user.hashed_password = hash_password(payload.new_password)
    record.used_at = now
    await db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id).values(revoked_at=now))
