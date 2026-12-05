import asyncio
import logging
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer
from starlette import status

from app.core.dependencies import get_current_user
from app.core.repository_urls import REPOSITORY_URL_ERROR, normalize_repository_url
from app.crud.projects import get_project_for_user
from app.db.session import get_db
from app.models.analyse_model import Analyse, AnalysisStatus
from app.models.project_model import Project
from app.models.sprint_model import Sprint
from app.models.team_model import Team
from app.models.user_model import User
from app.repositories.analysis_repository import AnalysisRepository, visible_analyses
from app.schemas.analysis_schemas import AnalysisCreate, AnalysisHistoryItem, AnalysisResponse, AnalysisSaveProject
from app.schemas.project_schemas import ProjectRead
from app.tasks.analysis_tasks import run_repository_analysis_task

logger = logging.getLogger(__name__)
analysis_router = APIRouter(prefix="/analyses", tags=["Analyses"])


async def _enqueue(analysis: Analyse, db: AsyncSession) -> None:
    try:
        await asyncio.to_thread(
            run_repository_analysis_task.apply_async, args=(analysis.id,), task_id=analysis.task_id
        )
        logger.info("Queued analysis %s", analysis.id)
    except Exception as exc:
        logger.exception("Could not queue analysis %s", analysis.id)
        await db.execute(
            update(Analyse)
            .where(
                Analyse.id == analysis.id,
                Analyse.task_id == analysis.task_id,
                Analyse.status == AnalysisStatus.PENDING,
            )
            .values(
                status=AnalysisStatus.FAILED,
                error_message="Задачу не удалось отправить в очередь. Повторите запуск позднее.",
                completed_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Очередь анализа временно недоступна. Повторите запрос позднее.",
        ) from exc


def _saved_repository_url(value: str) -> str:
    try:
        return normalize_repository_url(value)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, REPOSITORY_URL_ERROR) from exc


@analysis_router.post("/", response_model=AnalysisResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_repository_analysis(
    payload: AnalysisCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo_url = payload.repo_url
    branch = None
    if payload.project_id:
        project = await get_project_for_user(db, payload.project_id, current_user)
        repo_url = _saved_repository_url(project.repo_url)
        if payload.repo_url and payload.repo_url != repo_url:
            raise HTTPException(status.HTTP_409_CONFLICT, "Репозиторий проекта изменился. Обновите страницу.")
        branch = project.branch

    if payload.sprint_id:
        sprint = await db.get(Sprint, payload.sprint_id)
        if sprint is None or sprint.project_id != payload.project_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Sprint not found for project")

    analysis = Analyse(
        repo_url=repo_url,
        branch=branch,
        user_id=current_user.id,
        project_id=payload.project_id,
        sprint_id=payload.sprint_id,
        timezone=payload.timezone,
        task_id=str(uuid4()),
    )
    db.add(analysis)
    await db.commit()
    await _enqueue(analysis, db)
    return analysis


@analysis_router.get("", response_model=list[AnalysisHistoryItem])
async def list_analyses(
    project_id: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    filters = [visible_analyses(current_user.id)]
    if project_id:
        await get_project_for_user(db, project_id, current_user)
        filters.append(Analyse.project_id == project_id)

    await AnalysisRepository(db).fail_expired(*filters)
    query = (
        select(Analyse)
        .options(defer(Analyse.metrics_result, raiseload=True))
        .where(*filters)
        .order_by(Analyse.created_at.desc(), Analyse.id.desc())
    )
    return (await db.scalars(query.offset(offset).limit(limit))).all()


@analysis_router.get("/{analysis_id}", response_model=AnalysisResponse)
async def get_analysis_status(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    filters = (Analyse.id == analysis_id, visible_analyses(current_user.id))
    await AnalysisRepository(db).fail_expired(*filters)
    analysis = await db.scalar(select(Analyse).where(*filters))
    if analysis is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    return analysis


@analysis_router.post("/{analysis_id}/retry", response_model=AnalysisResponse, status_code=status.HTTP_202_ACCEPTED)
async def retry_repository_analysis(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    filters = (Analyse.id == analysis_id, Analyse.user_id == current_user.id, visible_analyses(current_user.id))
    await AnalysisRepository(db).fail_expired(*filters)
    analysis = await db.scalar(select(Analyse).where(*filters).with_for_update())
    if analysis is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    if analysis.status != AnalysisStatus.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Повторный запуск доступен только для прерванного анализа.")

    analysis.repo_url = _saved_repository_url(analysis.repo_url)
    analysis.status = AnalysisStatus.PENDING
    analysis.metrics_result = None
    analysis.error_message = None
    analysis.completed_at = None
    analysis.started_at = None
    analysis.task_id = str(uuid4())
    await db.commit()
    await _enqueue(analysis, db)
    return analysis


@analysis_router.post("/{analysis_id}/save-as-project", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def save_analysis_as_project(
    analysis_id: str,
    payload: AnalysisSaveProject,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await db.scalar(
        select(Analyse)
        .where(Analyse.id == analysis_id, Analyse.user_id == current_user.id, visible_analyses(current_user.id))
        .with_for_update()
    )
    if analysis is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    if analysis.status != AnalysisStatus.COMPLETED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Сохранить как проект можно только завершённый анализ.")
    if analysis.project_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот анализ уже связан с проектом.")

    team = await db.scalar(select(Team).where(Team.id == payload.team_id, Team.owner_id == current_user.id))
    if team is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team not found")

    project = Project(
        team_id=team.id,
        name=payload.name,
        repo_url=_saved_repository_url(analysis.repo_url),
        branch=analysis.branch or "main",
        timezone=analysis.timezone or "UTC",
    )
    db.add(project)
    await db.flush()
    analysis.project_id = project.id
    await db.commit()
    logger.info("Saved analysis %s as project %s", analysis_id, project.id)
    return project
