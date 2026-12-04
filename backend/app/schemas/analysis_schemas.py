from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.models.analyse_model import AnalysisStatus
from app.schemas.metrics_schemas import AnalysisResult


class AnalysisCreate(BaseModel):
    repo_url: HttpUrl
    project_id: str | None = None


class AnalysisSaveProject(BaseModel):
    team_id: str
    name: str = Field(min_length=1, max_length=160)


class AnalysisResponse(BaseModel):
    id: str
    repo_url: str
    status: AnalysisStatus
    metrics_result: AnalysisResult | None = None
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
