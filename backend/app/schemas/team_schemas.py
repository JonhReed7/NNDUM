from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TeamName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class TeamCreate(BaseModel):
    name: TeamName


class TeamUpdate(BaseModel):
    name: TeamName


class TeamMemberCreate(BaseModel):
    user_id: str
    role: str = Field(default="member", min_length=1, max_length=40)
    git_email: str = Field(min_length=3, max_length=320)


class TeamMemberUpdate(BaseModel):
    role: str = Field(min_length=1, max_length=40)
    git_email: str | None = Field(default=None, max_length=320)


class TeamMemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    role: str
    git_email: str


class TeamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    owner_id: str
    created_at: datetime

