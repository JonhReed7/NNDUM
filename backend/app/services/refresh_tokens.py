import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import update, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token_model import RefreshToken
from app.models.user_model import User


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


async def issue_refresh_token(db: AsyncSession, user_id: str, family_id: str | None = None) -> str:
    raw = secrets.token_urlsafe(48)
    db.add(RefreshToken(
        id=str(uuid4()), user_id=user_id, family_id=family_id or str(uuid4()),
        token_hash=_digest(raw), expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    ))
    await db.flush()
    return raw


async def rotate_refresh_token(db: AsyncSession, raw: str) -> tuple[User, str] | None:
    token = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == _digest(raw)).with_for_update())
    if token is None:
        return None
    now = datetime.now(timezone.utc)
    if token.revoked_at is not None:
        await db.execute(update(RefreshToken).where(RefreshToken.family_id == token.family_id).values(revoked_at=now))
        await db.commit()
        return None
    if token.expires_at <= now:
        return None
    token.revoked_at = now
    user = await db.get(User, token.user_id)
    if user is None:
        return None
    return user, await issue_refresh_token(db, user.id, token.family_id)


async def revoke_refresh_token(db: AsyncSession, raw: str, user_id: str) -> None:
    token = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == _digest(raw)))
    if token is not None and token.user_id == user_id:
        token.revoked_at = datetime.now(timezone.utc)
