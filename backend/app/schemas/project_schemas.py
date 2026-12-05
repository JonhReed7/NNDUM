from datetime import datetime

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.repository_urls import RepositoryUrl
from app.core.timezone_utils import normalize_timezone_name

ProjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
ProjectBranch = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class ProjectCreate(BaseModel):
    team_id: str
    name: ProjectName
    repo_url: RepositoryUrl
    branch: ProjectBranch = "main"
    timezone: str = Field(default="UTC", min_length=1, max_length=80)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return normalize_timezone_name(value)


class ProjectUpdate(BaseModel):
    name: ProjectName | None = None
    repo_url: RepositoryUrl | None = None
    branch: ProjectBranch | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=80)

    @field_validator("name", "repo_url", "branch", "timezone", mode="before")
    @classmethod
    def reject_null_update(cls, value):
        if value is None:
            raise ValueError("Project fields cannot be null")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        return normalize_timezone_name(value) if value is not None else None


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    team_id: str
    name: str
    repo_url: str
    branch: str
    timezone: str
    created_at: datetime

