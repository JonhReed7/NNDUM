from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    first_name: str | None
    last_name: str | None
    username: str
    email: str | None
    has_github_connected: bool
    has_google_connected: bool


class ProfileUpdate(BaseModel):
    first_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
