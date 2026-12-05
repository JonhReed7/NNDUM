import asyncio
import hashlib
import json
import secrets
from base64 import urlsafe_b64encode
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import HTTPException, Request, Response, status
from pydantic import EmailStr, TypeAdapter, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.github_credentials import github_cipher

Provider = Literal["google", "github"]
STATE_MAX_AGE = 900
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
google_keys = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=5)
email_type = TypeAdapter(EmailStr)


@dataclass(frozen=True)
class OAuthProvider:
    client_id: str
    client_secret: str
    redirect_uri: str
    authorize_url: str
    token_url: str
    scope: str


@dataclass(frozen=True)
class Identity:
    subject: str
    username: str
    email: str | None
    name: str | None
    github_token: str | None = None


def provider_config(provider: Provider) -> OAuthProvider:
    if provider == "google":
        config = OAuthProvider(
            settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET, settings.GOOGLE_REDIRECT_URI,
            "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
            "openid email profile",
        )
    else:
        config = OAuthProvider(
            settings.GITHUB_CLIENT_ID, settings.GITHUB_CLIENT_SECRET, settings.GITHUB_REDIRECT_URI,
            "https://github.com/login/oauth/authorize", "https://github.com/login/oauth/access_token",
            "read:user user:email repo",
        )
    if config.client_id in {"", "local-placeholder"} or config.client_secret in {"", "local-placeholder"}:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "OAuth provider is not configured")
    if provider == "github":
        try:
            github_cipher()
        except ValueError as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "OAuth provider is not configured") from exc
    return config


def _cookie_name(provider: Provider, secure: bool) -> str:
    return f"{'__Host-' if secure else ''}devpulse_oauth_{provider}"


async def start_oauth(provider: Provider, response: Response, link_user_id: str | None) -> str:
    config = provider_config(provider)
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(32)
    challenge = urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    nonce = secrets.token_urlsafe(32)
    try:
        async with Redis.from_url(settings.OAUTH_STATE_REDIS_URL, socket_timeout=3) as redis:
            await redis.set(
                f"oauth:{provider}:{state}",
                json.dumps({"verifier": verifier, "nonce": nonce, "link_user_id": link_user_id}),
                ex=STATE_MAX_AGE,
            )
    except RedisError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "OAuth state store is unavailable") from exc

    secure = config.redirect_uri.startswith("https://")
    response.set_cookie(
        _cookie_name(provider, secure), state, max_age=STATE_MAX_AGE, path="/",
        httponly=True, secure=secure, samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    params = {
        "client_id": config.client_id, "redirect_uri": config.redirect_uri,
        "response_type": "code", "scope": config.scope, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    }
    if provider == "google":
        params["nonce"] = nonce
    return f"{config.authorize_url}?{urlencode(params)}"


async def consume_oauth(
    provider: Provider, config: OAuthProvider, request: Request, response: Response, state: str,
) -> dict:
    secure = config.redirect_uri.startswith("https://")
    cookie_name = _cookie_name(provider, secure)
    cookie = request.cookies.get(cookie_name, "")
    if not secrets.compare_digest(cookie.encode(), state.encode()):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "OAuth session expired. Start again.")
    try:
        async with Redis.from_url(settings.OAUTH_STATE_REDIS_URL, socket_timeout=3) as redis:
            attempt = await redis.getdel(f"oauth:{provider}:{state}")
    except RedisError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "OAuth state store is unavailable") from exc
    if attempt is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "OAuth session expired. Start again.")
    response.delete_cookie(cookie_name, path="/", httponly=True, secure=secure, samesite="lax")
    response.headers["Cache-Control"] = "no-store"
    return json.loads(attempt)


def _normalized_email(value: object) -> str | None:
    try:
        return email_type.validate_python(value).lower()
    except ValidationError:
        return None


def _google_identity(id_token: str, client_id: str, nonce: str) -> Identity:
    key = google_keys.get_signing_key_from_jwt(id_token)
    claims = jwt.decode(
        id_token, key.key, algorithms=["RS256"], audience=client_id, issuer=list(GOOGLE_ISSUERS),
        options={"require": ["iss", "aud", "exp", "iat", "sub", "nonce"]},
    )
    if claims["nonce"] != nonce or claims.get("azp", client_id) != client_id or not claims["sub"]:
        raise jwt.InvalidTokenError("Google identity does not match the OAuth request")
    verified = claims.get("email_verified")
    email = _normalized_email(claims.get("email")) if verified is True or verified == "true" else None
    if email is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google account must have a verified email")
    return Identity(claims["sub"], email.split("@", 1)[0], email, claims.get("name"))


async def _github_identity(client: httpx.AsyncClient, token: str) -> Identity:
    headers = {
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    profile = await client.get("https://api.github.com/user", headers=headers)
    profile.raise_for_status()
    data = profile.json()
    user_id = data.get("id")
    login = data.get("login")
    if type(user_id) is not int or user_id <= 0 or not isinstance(login, str) or not login:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "GitHub returned an incomplete identity")

    emails = await client.get("https://api.github.com/user/emails", headers=headers)
    emails.raise_for_status()
    email = next((
        _normalized_email(item.get("email"))
        for item in emails.json() if item.get("primary") is True and item.get("verified") is True
    ), None)
    if email is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "GitHub account must have a verified primary email")
    return Identity(str(user_id), login, email, data.get("name"), token)


async def exchange_oauth_code(
    provider: Provider, config: OAuthProvider, code: str, attempt: dict
) -> Identity:
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            result = await client.post(config.token_url, headers={"Accept": "application/json"}, data={
                "client_id": config.client_id, "client_secret": config.client_secret,
                "redirect_uri": config.redirect_uri, "grant_type": "authorization_code",
                "code": code, "code_verifier": attempt["verifier"],
            })
            if result.is_server_error:
                result.raise_for_status()
            tokens = result.json()
            token = tokens.get("id_token" if provider == "google" else "access_token")
            if result.is_error or not isinstance(token, str) or not token:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "OAuth code was rejected")
            if provider == "google":
                return await asyncio.to_thread(_google_identity, token, config.client_id, attempt["nonce"])
            return await _github_identity(client, token)
    except (httpx.HTTPError, jwt.PyJWKClientConnectionError, ValueError, AttributeError) as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "OAuth provider is unavailable") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "OAuth identity could not be verified") from exc
