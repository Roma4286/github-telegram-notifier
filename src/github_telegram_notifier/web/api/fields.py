from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from ...github_urls import normalize_repo_url

RepoUrl = Annotated[
    str,
    AfterValidator(normalize_repo_url),
    Field(examples=["https://github.com/owner/repo"]),
]
EventCodes = Annotated[list[str], Field(min_length=1, examples=[["push", "issues"]])]
Title = Annotated[str, Field(min_length=1, max_length=255, examples=["My project"])]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)
