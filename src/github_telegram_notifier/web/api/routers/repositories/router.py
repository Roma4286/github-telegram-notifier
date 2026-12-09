from fastapi import APIRouter, HTTPException, status

from .....models import Github_repository, User
from .....repositories import GithubRepoRepository
from ...deps import CurrentUser, SessionDep
from ...services import add_repository, remove_repository
from .schemes import RepositoryCreate, RepositoryOut, RepositoryUpdate

router = APIRouter(prefix="/repositories", tags=["repositories"])


async def get_user_repository(
    repos: GithubRepoRepository, user: User, id: int
) -> Github_repository:
    repo = await repos.get(id)
    if repo is None or repo.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Repository not found")
    return repo


@router.get("")
async def list_repositories(
    user: CurrentUser, session: SessionDep
) -> list[RepositoryOut]:
    repos = await GithubRepoRepository(session).get_by_user(user.id)
    return [RepositoryOut.model_validate(repo) for repo in repos]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_repository(
    data: RepositoryCreate, user: CurrentUser, session: SessionDep
) -> RepositoryOut:
    """Adds a repository and creates a webhook for it on GitHub.

    Needs the user's GitHub token with admin rights on the repository.
    """
    repos = GithubRepoRepository(session)
    if await repos.get_by_user_and_url(user.id, data.url) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Repository is already added")
    repo = await add_repository(session, user, data.url, data.title)
    return RepositoryOut.model_validate(repo)


@router.get("/{id}")
async def get_repository(
    id: int, user: CurrentUser, session: SessionDep
) -> RepositoryOut:
    repo = await get_user_repository(GithubRepoRepository(session), user, id)
    return RepositoryOut.model_validate(repo)


@router.patch("/{id}")
async def update_repository(
    id: int, data: RepositoryUpdate, user: CurrentUser, session: SessionDep
) -> RepositoryOut:
    repos = GithubRepoRepository(session)
    repo = await get_user_repository(repos, user, id)
    repo = await repos.update(repo, title=data.title)
    return RepositoryOut.model_validate(repo)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_repository(id: int, user: CurrentUser, session: SessionDep) -> None:
    """Also deletes its subscriptions and, if nobody else tracks it, its webhook."""
    repo = await get_user_repository(GithubRepoRepository(session), user, id)
    await remove_repository(session, user, repo)
