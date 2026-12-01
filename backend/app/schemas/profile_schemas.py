from pydantic import BaseModel, ConfigDict, Field


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    first_name: str | None
    last_name: str | None
    username: str
    email: str | None


class ProfileUpdate(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
