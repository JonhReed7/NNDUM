from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from app.core.timezone_utils import normalize_timezone_name


class ProjectCreate(BaseModel):
    team_id: str
    name: str = Field(min_length=1, max_length=160)
    repo_url: HttpUrl
    branch: str = Field(default="main", min_length=1, max_length=255)
    timezone: str = Field(default="UTC", min_length=1, max_length=80)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return normalize_timezone_name(value)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    repo_url: HttpUrl | None = None
    branch: str | None = Field(default=None, min_length=1, max_length=255)
    timezone: str | None = Field(default=None, min_length=1, max_length=80)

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

