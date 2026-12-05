from datetime import datetime, timedelta, timezone
import logging

from cryptography.fernet import InvalidToken

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analyse_model import Analyse, AnalysisStatus
from app.models.user_model import User
from app.models.sprint_model import Sprint
from app.models.project_model import Project
from app.models.team_member_model import TeamMember
from app.models.team_model import Team
from app.core.config import settings
from app.core.github_credentials import github_cipher


INTERRUPTED_MESSAGE = "Расчёт прерван. Запустите анализ повторно."
logger = logging.getLogger(__name__)


def visible_analyses(user_id: str):
    is_member = (
        select(TeamMember.id)
        .where(TeamMember.team_id == Team.id, TeamMember.user_id == user_id)
        .exists()
    )
    team_access = (
        select(Project.id)
        .join(Team, Team.id == Project.team_id)
        .where(Project.id == Analyse.project_id, or_(Team.owner_id == user_id, is_member))
        .exists()
    )
    return or_(and_(Analyse.project_id.is_(None), Analyse.user_id == user_id), team_access)


class AnalysisRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, analysis_id: str) -> Analyse | None:
        return await self._session.scalar(
            select(Analyse).where(Analyse.id == analysis_id)
        )

    async def claim_for_processing(self, analysis_id: str, task_id: str | None, redelivered: bool) -> bool:
        now = datetime.now(timezone.utc)
        matches_task = or_(Analyse.task_id == task_id, Analyse.task_id.is_(None))
        if redelivered:
            await self._session.execute(
                update(Analyse)
                .where(Analyse.id == analysis_id, matches_task, Analyse.status == AnalysisStatus.IN_PROGRESS)
                .values(status=AnalysisStatus.FAILED, error_message=INTERRUPTED_MESSAGE, completed_at=now)
            )
        result = await self._session.execute(
            update(Analyse)
            .where(
                Analyse.id == analysis_id,
                matches_task,
                Analyse.status == AnalysisStatus.PENDING,
            )
            .values(status=AnalysisStatus.IN_PROGRESS, started_at=now)
        )
        await self._session.commit()
        return result.rowcount == 1

    async def finish(self, analysis_id: str, task_id: str | None, **values) -> None:
        await self._session.execute(
            update(Analyse)
            .where(
                Analyse.id == analysis_id,
                Analyse.status == AnalysisStatus.IN_PROGRESS,
                or_(Analyse.task_id == task_id, Analyse.task_id.is_(None)),
            )
            .values(completed_at=datetime.now(timezone.utc), **values)
        )
        await self._session.commit()

    async def fail_expired(self, *filters) -> None:
        now = datetime.now(timezone.utc)
        await self._session.execute(
            update(Analyse)
            .where(
                *filters,
                Analyse.status == AnalysisStatus.IN_PROGRESS,
                or_(
                    Analyse.started_at.is_(None),
                    Analyse.started_at < now - timedelta(seconds=settings.ANALYSIS_TIME_LIMIT + 60),
                ),
            )
            .values(status=AnalysisStatus.FAILED, error_message=INTERRUPTED_MESSAGE, completed_at=now)
        )

    async def get_sprint(self, sprint_id: str | None) -> Sprint | None:
        if sprint_id is None:
            return None
        return await self._session.get(Sprint, sprint_id)

    async def get_project_timezone(self, project_id: str | None) -> str | None:
        if project_id is None:
            return None
        project = await self._session.get(Project, project_id)
        return project.timezone if project is not None else None

    async def get_user_github_token(self, user_id: str | None) -> str | None:
        if user_id is None:
            return None
        user = await self._session.get(User, user_id)
        if user is None or not user.has_github_connected:
            return None
        try:
            return github_cipher().decrypt(user.github_access_token.encode()).decode()
        except (InvalidToken, ValueError):
            logger.warning("GitHub credentials could not be decrypted. The user must reconnect GitHub.")
            return None

    async def add(self, analysis: Analyse) -> None:
        self._session.add(analysis)
        await self._session.flush()

    async def save(self) -> None:
        await self._session.flush()

    async def commit(self) -> None:
        await self._session.commit()
