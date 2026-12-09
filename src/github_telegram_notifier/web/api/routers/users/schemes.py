from datetime import datetime

from pydantic import BaseModel, Field

from .....models import UserRole
from ...fields import ORMModel


class UserOut(ORMModel):
    id: int
    username: str
    role: UserRole
    has_github_token: bool
    created_at: datetime


class GithubTokenIn(BaseModel):
    token: str = Field(
        min_length=1, examples=["ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"]
    )
