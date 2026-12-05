from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING


from sqlalchemy import DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.team_member_model import TeamMember
    from app.models.team_model import Team


class User(Base):
    __tablename__ = "users"

    first_name: Mapped[str | None] = mapped_column(nullable=True)
    last_name: Mapped[str | None] = mapped_column(nullable=True)
    username: Mapped[str] = mapped_column(nullable=False)
    email: Mapped[str | None] = mapped_column(unique=True, nullable=True)
    github_access_token: Mapped[str | None] = mapped_column(nullable=True)
    github_user_id: Mapped[str | None] = mapped_column(unique=True, nullable=True)
    google_subject: Mapped[str | None] = mapped_column(unique=True, nullable=True)

    hashed_password: Mapped[str | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=True,
    )

    owned_teams: Mapped[list["Team"]] = relationship(back_populates="owner")
    team_memberships: Mapped[list["TeamMember"]] = relationship(back_populates="user")

    @property
    def has_github_connected(self) -> bool:
        return bool(self.github_user_id and self.github_access_token)

    @property
    def has_google_connected(self) -> bool:
        return bool(self.google_subject)
