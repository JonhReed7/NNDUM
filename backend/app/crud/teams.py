from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.team_member_model import TeamMember
from app.models.team_model import Team
from app.models.user_model import User
from app.schemas.team_schemas import (
    TeamCreate,
    TeamMemberCreate,
    TeamMemberRead,
    TeamMemberUpdate,
    TeamRead,
    TeamUpdate,
)

team_router = APIRouter(prefix="/teams", tags=["Teams"])


async def _get_team_for_user(db: AsyncSession, team_id: str, user: User) -> Team:
    team = await db.scalar(
        select(Team)
        .outerjoin(TeamMember, TeamMember.team_id == Team.id)
        .where(
            Team.id == team_id,
            or_(Team.owner_id == user.id, TeamMember.user_id == user.id),
        )
    )
    if team is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team not found")
    return team


async def _require_owner(team: Team, user: User) -> None:
    if team.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the team owner can do this")


async def _flush_team_name(db: AsyncSession) -> None:
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Команда с таким названием уже существует.") from exc


@team_router.post("", response_model=TeamRead, status_code=status.HTTP_201_CREATED)
async def create_team(
    payload: TeamCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    team = Team(name=payload.name.strip(), owner_id=user.id)
    db.add(team)
    await _flush_team_name(db)
    return team


@team_router.get("", response_model=list[TeamRead])
async def list_teams(
    search: str | None = Query(default=None, max_length=120),
    role: str | None = Query(default=None, pattern="^(owner|member)$"),
    sort: str = Query(default="created_at", pattern="^(created_at|name)$"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    membership = TeamMember.team_id == Team.id
    query = select(Team).outerjoin(TeamMember, membership).where(
        or_(Team.owner_id == user.id, TeamMember.user_id == user.id)
    )
    if role == "owner":
        query = query.where(Team.owner_id == user.id)
    elif role == "member":
        query = query.where(Team.owner_id != user.id, TeamMember.user_id == user.id)
    if search:
        query = query.where(Team.name.ilike(f"%{search.strip()}%"))
    sort_column = Team.name if sort == "name" else Team.created_at
    query = query.order_by(sort_column.asc() if order == "asc" else sort_column.desc(), Team.id)
    result = await db.scalars(query.offset(offset).limit(limit).distinct())
    return result.all()


@team_router.get("/{team_id}", response_model=TeamRead)
async def get_team(
    team_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _get_team_for_user(db, team_id, user)


@team_router.patch("/{team_id}", response_model=TeamRead)
async def update_team(
    team_id: str,
    payload: TeamUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    team = await _get_team_for_user(db, team_id, user)
    await _require_owner(team, user)
    team.name = payload.name.strip()
    await _flush_team_name(db)
    return team


@team_router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_team(
    team_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    team = await _get_team_for_user(db, team_id, user)
    await _require_owner(team, user)
    await db.delete(team)


@team_router.get("/{team_id}/members", response_model=list[TeamMemberRead])
async def list_team_members(
    team_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _get_team_for_user(db, team_id, user)
    return list(
        (await db.scalars(select(TeamMember).where(TeamMember.team_id == team_id))).all()
    )


@team_router.post(
    "/{team_id}/members",
    response_model=TeamMemberRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_team_member(
    team_id: str,
    payload: TeamMemberCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    team = await _get_team_for_user(db, team_id, user)
    await _require_owner(team, user)
    member_user = await db.get(User, payload.user_id)
    if member_user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if member_user.id == team.owner_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Владелец уже входит в команду.")
    if not await db.scalar(select(Team.id).where(Team.id == team_id).with_for_update()):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team not found")
    existing = await db.scalar(
        select(TeamMember).where(
            TeamMember.team_id == team_id, TeamMember.user_id == payload.user_id
        )
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "User is already a team member")
    member = TeamMember(
        team_id=team_id,
        user_id=payload.user_id,
        role=payload.role,
        git_email=payload.git_email,
    )
    db.add(member)
    await db.flush()
    return member


@team_router.patch("/{team_id}/members/{user_id}", response_model=TeamMemberRead)
async def update_team_member(
    team_id: str,
    user_id: str,
    payload: TeamMemberUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    team = await _get_team_for_user(db, team_id, user)
    await _require_owner(team, user)
    member = await db.scalar(
        select(TeamMember).where(
            TeamMember.team_id == team_id, TeamMember.user_id == user_id
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team member not found")
    member.role = payload.role
    if payload.git_email is not None:
        member.git_email = payload.git_email
    await db.flush()
    return member


@team_router.delete("/{team_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_team_member(
    team_id: str,
    user_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    team = await _get_team_for_user(db, team_id, user)
    await _require_owner(team, user)
    member = await db.scalar(
        select(TeamMember).where(
            TeamMember.team_id == team_id, TeamMember.user_id == user_id
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Team member not found")
    await db.delete(member)
