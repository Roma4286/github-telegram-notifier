from fastapi import APIRouter, HTTPException, status

from .....models import Subscribe, User
from .....repositories import (
    GithubRepoRepository,
    SubscribeRepository,
    TelegramChatRepository,
)
from ...deps import CurrentUser, SessionDep
from ...services import add_repository, get_events
from ..chats.router import get_user_chat
from .schemes import SubscriptionCreate, SubscriptionOut, SubscriptionUpdate

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


async def get_user_subscription(
    subs: SubscribeRepository, user: User, id: int
) -> Subscribe:
    sub = await subs.get_with_relations(id)
    if sub is None or sub.telegram_chat.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subscription not found")
    return sub


@router.get("")
async def list_subscriptions(
    user: CurrentUser, session: SessionDep
) -> list[SubscriptionOut]:
    subs = await SubscribeRepository(session).get_by_user(user.id)
    return [SubscriptionOut.model_validate(sub) for sub in subs]


@router.post("")
async def subscribe(
    data: SubscriptionCreate, user: CurrentUser, session: SessionDep
) -> SubscriptionOut:
    """Subscribes a linked Telegram chat to events of a GitHub repository.

    The chat must be linked first (POST /api/chats/link). The repository
    is added if needed, which needs the user's GitHub token. If the chat is
    already subscribed to the repository, the subscription gets the new
    title and events.
    """
    await get_user_chat(TelegramChatRepository(session), user, data.telegram_chat_id)
    await get_events(session, data.events)
    repos = GithubRepoRepository(session)
    if await repos.get_by_user_and_url(user.id, data.repository_url) is None:
        await add_repository(session, user, data.repository_url)

    sub = await SubscribeRepository(session).subscribe(
        user_id=user.id,
        telegram_chat_id=data.telegram_chat_id,
        repo_url=data.repository_url,
        title=data.title,
        event_codes=data.events,
    )
    return SubscriptionOut.model_validate(sub)


@router.get("/{id}")
async def get_subscription(
    id: int, user: CurrentUser, session: SessionDep
) -> SubscriptionOut:
    sub = await get_user_subscription(SubscribeRepository(session), user, id)
    return SubscriptionOut.model_validate(sub)


@router.patch("/{id}")
async def update_subscription(
    id: int, data: SubscriptionUpdate, user: CurrentUser, session: SessionDep
) -> SubscriptionOut:
    subs = SubscribeRepository(session)
    sub = await get_user_subscription(subs, user, id)
    fields = {}
    if data.title is not None:
        fields["title"] = data.title
    if data.events is not None:
        fields["events"] = list(await get_events(session, data.events))
    if fields:
        await subs.update(sub, **fields)
    sub = await subs.get_with_relations(id)
    return SubscriptionOut.model_validate(sub)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subscription(id: int, user: CurrentUser, session: SessionDep) -> None:
    subs = SubscribeRepository(session)
    await subs.delete(await get_user_subscription(subs, user, id))
