from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class TeamUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class TeamMemberCreate(BaseModel):
    user_id: str
    role: str = Field(default="member", min_length=1, max_length=40)
    git_email: str = Field(min_length=3, max_length=320)
    github_login: str | None = Field(default=None, min_length=1, max_length=80)


class TeamMemberUpdate(BaseModel):
    role: str = Field(min_length=1, max_length=40)
    git_email: str | None = Field(default=None, max_length=320)
    github_login: str | None = Field(default=None, min_length=1, max_length=80)


class TeamMemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    role: str
    git_email: str
    github_login: str | None = None


class TeamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    owner_id: str
    created_at: datetime

