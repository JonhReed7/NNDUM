from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analyse_model import Analyse, AnalysisStatus
from app.models.user_model import User
from app.models.sprint_model import Sprint
from app.models.project_model import Project
from app.models.team_member_model import TeamMember
from app.models.notification_model import Notification


class AnalysisRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add_notification(self, notification: Notification) -> None:
        self._session.add(notification)

    async def get(self, analysis_id: str) -> Analyse | None:
        return await self._session.scalar(
            select(Analyse).where(Analyse.id == analysis_id)
        )

    async def claim_for_processing(self, analysis_id: str) -> bool:
        result = await self._session.execute(
            update(Analyse)
            .where(
                Analyse.id == analysis_id,
                Analyse.status == AnalysisStatus.PENDING,
            )
            .values(status=AnalysisStatus.IN_PROGRESS)
        )
        await self._session.commit()
        return result.rowcount == 1

    async def get_sprint(self, sprint_id: str | None) -> Sprint | None:
        if sprint_id is None:
            return None
        return await self._session.get(Sprint, sprint_id)

    async def get_project_timezone(self, project_id: str | None) -> str | None:
        if project_id is None:
            return None
        project = await self._session.get(Project, project_id)
        return project.timezone if project is not None else None

    async def get_project_team_members(self, project_id: str) -> list[dict]:
        project = await self._session.get(Project, project_id)
        if project is None:
            return []
        members = (await self._session.execute(
            select(TeamMember, User)
            .join(User, User.id == TeamMember.user_id)
            .where(TeamMember.team_id == project.team_id)
        )).all()
        return [
            {"name": user.username, "github_login": member.github_login, "emails": [member.git_email]}
            for member, user in members
        ]

    async def get_user_github_token(self, user_id: str | None) -> str | None:
        if user_id is None:
            return None
        user = await self._session.get(User, user_id)
        return user.github_access_token if user is not None else None

    async def add(self, analysis: Analyse) -> None:
        self._session.add(analysis)
        await self._session.flush()

    async def save(self) -> None:
        await self._session.flush()

    async def commit(self) -> None:
        await self._session.commit()
