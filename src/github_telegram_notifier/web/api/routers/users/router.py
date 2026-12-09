from fastapi import APIRouter, status

from .....repositories import UserRepository
from ...deps import CurrentUser, SessionDep
from ...services import check_github_token
from .schemes import GithubTokenIn, UserOut

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def get_me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.put("/me/github-token", status_code=status.HTTP_204_NO_CONTENT)
async def set_github_token(
    data: GithubTokenIn, user: CurrentUser, session: SessionDep
) -> None:
    """The token is stored encrypted and is used to manage repository webhooks.

    It is checked on GitHub first: an invalid token, or a classic token
    without the 'admin:repo_hook' or 'repo' scope, is rejected with 400.
    """
    await check_github_token(data.token)
    await UserRepository(session).update(user, github_token=data.token)


@router.delete("/me/github-token", status_code=status.HTTP_204_NO_CONTENT)
async def delete_github_token(user: CurrentUser, session: SessionDep) -> None:
    await UserRepository(session).update(user, github_token=None)
