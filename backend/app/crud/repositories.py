from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.analyse_model import Analyse
from app.models.user_model import User
from app.models.project_model import Project
from app.models.team_model import Team
from app.repositories.analysis_repository import AnalysisRepository
from app.schemas.analysis_schemas import AnalysisResponse, AnalysisCreate

from app.services.analyzer import run_repository_analysis

analysis_router = APIRouter(prefix="/analyses", tags=["Analyses"])


@analysis_router.post(
    "/",
    response_model=AnalysisResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_repository_analysis(
    payload: AnalysisCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):

    github_token = None
    if current_user:
        github_token = current_user.github_access_token

    if payload.project_id:
        project = await db.get(Project, payload.project_id)
        if project is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
        team = await db.get(Team, project.team_id)
        if team.owner_id != current_user.id:
            from app.models.team_member_model import TeamMember
            from sqlalchemy import select

            membership = await db.scalar(
                select(TeamMember.id).where(
                    TeamMember.team_id == team.id,
                    TeamMember.user_id == current_user.id,
                )
            )
            if membership is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")

    new_analysis = Analyse(
        repo_url=str(payload.repo_url),
        user_id=current_user.id,
        project_id=payload.project_id,
    )
    db.add(new_analysis)
    await db.commit()
    await db.refresh(new_analysis)

    background_tasks.add_task(
        run_repository_analysis,
        analysis_id=new_analysis.id,
        github_token=github_token,
    )

    return new_analysis


@analysis_router.get("/{analysis_id}", response_model=AnalysisResponse)
async def get_analysis_status(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
):
    analysis = await AnalysisRepository(db).get(analysis_id)
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis task not found",
        )
    return analysis
