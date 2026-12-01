
from __future__ import annotations
from datetime import datetime
from typing import List, TYPE_CHECKING

from sqlalchemy import DateTime, func, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.sprint_model import Sprint
    from app.models.team_model import Team
    from app.models.analyse_model import Analyse

class Project(Base):
    __tablename__ = 'projects'
    team_id: Mapped[str] = mapped_column(ForeignKey('teams.id', ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(nullable=False)
    repo_url: Mapped[str] = mapped_column(nullable=False)
    branch: Mapped[str] = mapped_column(default="main")
    timezone: Mapped[str] = mapped_column(default="UTC+0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    team: Mapped["Team"] = relationship(back_populates="projects")
    sprints: Mapped[List["Sprint"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    analyses: Mapped[List["Analyse"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


