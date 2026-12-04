from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from app.core.timezone_utils import normalize_timezone_name
from app.models.analyse_model import AnalysisStatus
from app.schemas.metrics_schemas import AnalysisResult


class AnalysisCreate(BaseModel):
    repo_url: HttpUrl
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
        return self


class AnalysisSaveProject(BaseModel):
    team_id: str
    name: str = Field(min_length=1, max_length=160)


class AnalysisResponse(BaseModel):
    id: str
    repo_url: str
    project_id: str | None = None
    sprint_id: str | None = None
    timezone: str | None = None
    status: AnalysisStatus
    metrics_result: AnalysisResult | None = None
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
