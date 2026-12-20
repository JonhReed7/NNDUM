from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SprintCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    start_date: datetime
    end_date: datetime

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        return self


class SprintRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    name: str
    start_date: datetime
    end_date: datetime
    status: str


class SprintUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    start_date: datetime | None = None
    end_date: datetime | None = None
