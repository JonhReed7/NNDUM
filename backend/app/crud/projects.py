from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.analyse_model import Analyse, AnalysisStatus
from app.models.project_model import Project
from app.models.sprint_model import Sprint
from app.models.team_member_model import TeamMember
from app.models.team_model import Team
from app.models.user_model import User
from app.schemas.project_schemas import ProjectCreate, ProjectRead, ProjectUpdate
from app.schemas.sprint_schemas import SprintCreate, SprintRead, SprintUpdate

project_router = APIRouter(prefix="/projects", tags=["Projects"])


async def _get_project_for_user(
    db: AsyncSession, project_id: str, user: User
) -> Project:
    project = await db.scalar(
        select(Project)
        .join(Team, Team.id == Project.team_id)
        .outerjoin(TeamMember, TeamMember.team_id == Team.id)
        .where(
            Project.id == project_id,
            or_(Team.owner_id == user.id, TeamMember.user_id == user.id),
        )
    )
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return project


@project_router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    team = await db.scalar(
        select(Team)
        .outerjoin(TeamMember, TeamMember.team_id == Team.id)
        .where(
            Team.id == payload.team_id,
            or_(Team.owner_id == user.id, TeamMember.user_id == user.id),
        )
    )
    if team is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team not found")
    if team.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the team owner can add projects")
    project = Project(
        team_id=team.id,
        name=payload.name.strip(),
        repo_url=str(payload.repo_url),
        branch=payload.branch,
        timezone=payload.timezone,
    )
    db.add(project)
    await db.flush()
    return project


@project_router.get("", response_model=list[ProjectRead])
async def list_projects(
    search: str | None = Query(default=None, max_length=160),
    team_id: str | None = None,
    analysis_status: AnalysisStatus | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    sort: str = Query(default="created_at", pattern="^(created_at|name)$"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = (
        select(Project)
        .join(Team, Team.id == Project.team_id)
        .outerjoin(TeamMember, TeamMember.team_id == Team.id)
        .where(or_(Team.owner_id == user.id, TeamMember.user_id == user.id))
        .distinct()
    )
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(or_(Project.name.ilike(pattern), Project.repo_url.ilike(pattern)))
    if team_id:
        query = query.where(Project.team_id == team_id)
    if created_from:
        query = query.where(Project.created_at >= created_from)
    if created_to:
        query = query.where(Project.created_at <= created_to)
    if analysis_status:
        latest_status = (
            select(Analyse.status)
            .where(Analyse.project_id == Project.id)
            .order_by(Analyse.created_at.desc())
            .limit(1)
            .scalar_subquery()
        )
        query = query.where(latest_status == analysis_status)
    sort_column = Project.name if sort == "name" else Project.created_at
    query = query.order_by(sort_column.asc() if order == "asc" else sort_column.desc())
    return (await db.scalars(query.offset(offset).limit(limit))).all()


@project_router.get("/{project_id}", response_model=ProjectRead)
async def get_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _get_project_for_user(db, project_id, user)


@project_router.patch("/{project_id}", response_model=ProjectRead)
async def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = await _get_project_for_user(db, project_id, user)
    team = await db.get(Team, project.team_id)
    if team.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the team owner can update projects")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "name" and value is not None:
            value = value.strip()
        if field == "repo_url" and value is not None:
            value = str(value)
        setattr(project, field, value)
    await db.flush()
    return project


@project_router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = await _get_project_for_user(db, project_id, user)
    team = await db.get(Team, project.team_id)
    if team.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the team owner can delete projects")
    await db.delete(project)


@project_router.get("/{project_id}/sprints", response_model=list[SprintRead])
async def list_project_sprints(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _get_project_for_user(db, project_id, user)
    result = await db.scalars(
        select(Sprint).where(Sprint.project_id == project_id).order_by(Sprint.start_date.desc())
    )
    return result.all()


@project_router.post(
    "/{project_id}/sprints",
    response_model=SprintRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_project_sprint(
    project_id: str,
    payload: SprintCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = await _get_project_for_user(db, project_id, user)
    team = await db.get(Team, project.team_id)
    if team.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the team owner can manage sprints")
    sprint = Sprint(
        project_id=project.id,
        name=payload.name.strip(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        status="completed" if payload.end_date < datetime.now(payload.end_date.tzinfo) else "active",
    )
    db.add(sprint)
    await db.flush()
    return sprint


@project_router.patch("/{project_id}/sprints/{sprint_id}", response_model=SprintRead)
async def update_project_sprint(
    project_id: str,
    sprint_id: str,
    payload: SprintUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = await _get_project_for_user(db, project_id, user)
    team = await db.get(Team, project.team_id)
    if team.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the team owner can manage sprints")
    sprint = await db.get(Sprint, sprint_id)
    if sprint is None or sprint.project_id != project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sprint not found")
    changes = payload.model_dump(exclude_unset=True)
    start = changes.get("start_date") or sprint.start_date
    end = changes.get("end_date") or sprint.end_date
    if end <= start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "end_date must be after start_date")
    for field, value in changes.items():
        if value is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{field} cannot be null")
        setattr(sprint, field, value.strip() if field == "name" else value)
    await db.flush()
    return sprint


@project_router.delete("/{project_id}/sprints/{sprint_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_sprint(
    project_id: str,
    sprint_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = await _get_project_for_user(db, project_id, user)
    team = await db.get(Team, project.team_id)
    if team.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the team owner can manage sprints")
    sprint = await db.get(Sprint, sprint_id)
    if sprint is None or sprint.project_id != project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sprint not found")
    await db.delete(sprint)
