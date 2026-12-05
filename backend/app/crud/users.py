from anyio import CapacityLimiter, to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.core.dependencies import get_current_user, get_optional_user
from app.core.github_credentials import github_cipher
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user_model import User
from app.schemas.profile_schemas import ProfileRead, ProfileUpdate
from app.schemas.user_schemas import OAuthCodeRequest, TokenResponse, UserLogin, UserRead, UserRegister
from app.services.oauth import Identity, Provider, consume_oauth, exchange_oauth_code, provider_config, start_oauth

user_router = APIRouter(prefix="/auth", tags=["Auth"])
profile_router = APIRouter(prefix="/users", tags=["Users"])
argon2_limit = CapacityLimiter(1)


@profile_router.get("/me", response_model=ProfileRead)
async def get_my_profile(user: User = Depends(get_current_user)):
    return user


@profile_router.patch("/me", response_model=ProfileRead)
async def update_my_profile(
    payload: ProfileUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    user.first_name = payload.first_name
    await db.flush()
    return user


def _session(user: User) -> TokenResponse:
    return TokenResponse(access_token=create_access_token(user), user=UserRead.model_validate(user))


@user_router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    user = User(
        email=str(payload.email).lower(),
        hashed_password=await to_thread.run_sync(hash_password, payload.password, limiter=argon2_limit),
        first_name=payload.first_name,
        last_name=payload.last_name,
        username=payload.username,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "User with this email already exists") from exc
    return _session(user)


@user_router.post("/login", response_model=TokenResponse)
async def login_user(payload: UserLogin, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if not user or not await to_thread.run_sync(
        verify_password, payload.password, user.hashed_password, limiter=argon2_limit
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    return _session(user)


class OAuthUrlResponse(BaseModel):
    url: str


@user_router.get("/{provider}/url", response_model=OAuthUrlResponse)
async def get_oauth_redirect(
    provider: Provider,
    response: Response,
    link: bool = False,
    user: User | None = Depends(get_optional_user),
):
    if link and user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in before connecting an OAuth account")
    url = await start_oauth(provider, response, user.id if link else None)
    return OAuthUrlResponse(url=url)


async def _oauth_user(
    db: AsyncSession, provider: Provider, identity: Identity, link_user_id: str | None,
) -> User:
    subject_field = User.google_subject if provider == "google" else User.github_user_id
    owner = await db.scalar(select(User).where(subject_field == identity.subject))
    if link_user_id:
        user = await db.scalar(select(User).where(User.id == link_user_id).with_for_update())
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in before connecting an OAuth account")
        # Refresh after locking; the same user may already be in this request's identity map.
        await db.refresh(user)
        if (owner and owner.id != user.id) or getattr(user, subject_field.key) not in (None, identity.subject):
            raise HTTPException(status.HTTP_409_CONFLICT, "An OAuth account is already connected")
    elif owner:
        user = owner
    else:
        email_exists = identity.email and await db.scalar(select(User.id).where(User.email == identity.email))
        if email_exists:
            raise HTTPException(status.HTTP_409_CONFLICT, "Sign in to your account and connect this provider in profile settings")
        names = identity.name.split(maxsplit=1) if isinstance(identity.name, str) else []
        user = User(
            email=identity.email, username=identity.username,
            first_name=names[0] if names else None, last_name=names[1] if len(names) == 2 else None,
        )
        db.add(user)

    setattr(user, subject_field.key, identity.subject)
    if provider == "github" and identity.github_token:
        user.github_access_token = github_cipher().encrypt(identity.github_token.encode()).decode("ascii")
    try:
        await db.commit()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Account already exists or is connected. Sign in again.") from exc
    return user


@user_router.post("/{provider}/callback", response_model=TokenResponse)
async def handle_oauth_callback(
    provider: Provider,
    payload: OAuthCodeRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
):
    config = provider_config(provider)
    attempt = await consume_oauth(provider, config, request, response, payload.state)
    link_user_id = attempt["link_user_id"]
    if link_user_id and (current_user is None or current_user.id != link_user_id):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in before connecting an OAuth account")
    identity = await exchange_oauth_code(provider, config, payload.code, attempt)
    return _session(await _oauth_user(db, provider, identity, link_user_id))
