from datetime import datetime

from pydantic import BaseModel

from ...fields import ORMModel, RepoUrl, Title


class RepositoryCreate(BaseModel):
    url: RepoUrl
    title: Title | None = None


class RepositoryUpdate(BaseModel):
    title: Title | None


class RepositoryOut(ORMModel):
    id: int
    url: str
    title: str | None
    webhook_id: int | None
    created_at: datetime
