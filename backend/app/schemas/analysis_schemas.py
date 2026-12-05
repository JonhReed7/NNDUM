from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.repository_urls import RepositoryUrl
from app.core.timezone_utils import normalize_timezone_name
from app.models.analyse_model import AnalysisStatus
from app.schemas.metrics_schemas import AnalysisResult


class AnalysisCreate(BaseModel):
    repo_url: RepositoryUrl | None = None
    project_id: str | None = None
    sprint_id: str | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=80)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        return normalize_timezone_name(value) if value is not None else None

    @model_validator(mode="after")
    def sprint_requires_project(self):
        if self.sprint_id and not self.project_id:
            raise ValueError("project_id is required when sprint_id is provided")
        if not self.project_id and not self.repo_url:
            raise ValueError("repo_url is required without a project")
        return self


class AnalysisSaveProject(BaseModel):
    team_id: str
    name: str = Field(min_length=1, max_length=160)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class AnalysisHistoryItem(BaseModel):
    id: str
    repo_url: str
    project_id: str | None = None
    sprint_id: str | None = None
    branch: str | None = None
    user_id: str | None = None
    timezone: str | None = None
    status: AnalysisStatus
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class AnalysisResponse(AnalysisHistoryItem):
    metrics_result: AnalysisResult | None = None
