import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.analyse_model import Analyse, AnalysisStatus
from app.models.project_model import Project
from app.models.sprint_model import Sprint
from app.models.team_member_model import TeamMember
from app.models.team_model import Team
from app.models.user_model import User
from app.repositories.analysis_repository import AnalysisRepository
from app.schemas.analysis_schemas import AnalysisCreate, AnalysisResponse, AnalysisSaveProject
from app.schemas.project_schemas import ProjectRead
from app.tasks.analysis_tasks import run_repository_analysis_task

logger = logging.getLogger(__name__)
analysis_router = APIRouter(prefix="/analyses", tags=["Analyses"])


async def _enqueue(analysis: Analyse, db: AsyncSession) -> None:
    try:
        run_repository_analysis_task.delay(analysis.id)
        logger.info("Queued analysis %s", analysis.id)
    except Exception as exc:
        logger.exception("Could not queue analysis %s", analysis.id)
        analysis.status = AnalysisStatus.FAILED
        analysis.error_message = "Задачу не удалось отправить в очередь. Повторите запуск позднее."
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Очередь анализа временно недоступна. Повторите запрос позднее.",
        ) from exc


@analysis_router.post(
    "/",
    response_model=AnalysisResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_repository_analysis(
    payload: AnalysisCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    selected_sprint = None
    if payload.sprint_id:
        selected_sprint = await db.get(Sprint, payload.sprint_id)
        if selected_sprint is None or selected_sprint.project_id != payload.project_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sprint not found for project")

    if payload.project_id:
        project = await db.get(Project, payload.project_id)
        if project is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
        team = await db.get(Team, project.team_id)
        if team.owner_id != current_user.id:
            membership = await db.scalar(
                select(TeamMember.id).where(
                    TeamMember.team_id == team.id,
                    TeamMember.user_id == current_user.id,
                )
            )
            if membership is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")

    analysis = Analyse(
        repo_url=str(payload.repo_url),
        user_id=current_user.id,
        project_id=payload.project_id,
        sprint_id=payload.sprint_id,
        timezone=payload.timezone,
    )
    db.add(analysis)
    await db.commit()
    await db.refresh(analysis)
    await _enqueue(analysis, db)
    return analysis


@analysis_router.post(
    "/{analysis_id}/retry",
    response_model=AnalysisResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_repository_analysis(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await AnalysisRepository(db).get(analysis_id)
    if analysis is None or analysis.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    if analysis.status != AnalysisStatus.FAILED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Повторный запуск доступен только для анализа со статусом failed.",
        )

    analysis.status = AnalysisStatus.PENDING
    analysis.metrics_result = None
    analysis.error_message = None
    analysis.completed_at = None
    await db.commit()
    await _enqueue(analysis, db)
    await db.refresh(analysis)
    return analysis


@analysis_router.get("/{analysis_id}", response_model=AnalysisResponse)
async def get_analysis_status(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await AnalysisRepository(db).get(analysis_id)
    if analysis is None or analysis.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis task not found",
        )
    return analysis


@analysis_router.get("/", response_model=list[AnalysisResponse])
async def list_analyses(
    project_id: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid pagination")
    query = select(Analyse).where(Analyse.user_id == current_user.id)
    if project_id:
        query = query.where(Analyse.project_id == project_id)
    query = query.order_by(Analyse.created_at.desc()).offset(offset).limit(limit)
    return (await db.scalars(query)).all()


@analysis_router.post(
    "/{analysis_id}/save-as-project",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
)
async def save_analysis_as_project(
    analysis_id: str,
    payload: AnalysisSaveProject,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await AnalysisRepository(db).get(analysis_id)
    if analysis is None or analysis.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    if analysis.status != AnalysisStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="????????? ??? ?????? ????? ?????? ??????????? ??????.",
        )
    if analysis.project_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="???? ?????? ??? ?????? ? ????????.",
        )

    team = await db.scalar(
        select(Team).where(Team.id == payload.team_id, Team.owner_id == current_user.id)
    )
    if team is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team not found")

    project = Project(
        team_id=team.id,
        name=payload.name.strip(),
        repo_url=analysis.repo_url,
        branch="main",
        timezone=analysis.timezone or "UTC",
    )
    db.add(project)
    await db.flush()
    analysis.project_id = project.id
    await db.commit()
    await db.refresh(project)
    logger.info("Saved analysis %s as project %s", analysis_id, project.id)
    return project
