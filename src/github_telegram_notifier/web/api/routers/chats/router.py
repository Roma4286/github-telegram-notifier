from fastapi import APIRouter, HTTPException, status

from .....models import Telegram_chat, User
from .....repositories import TelegramChatRepository
from ...deps import CurrentUser, SessionDep
from .schemes import ChatCreate, ChatOut, ChatUpdate

router = APIRouter(prefix="/chats", tags=["chats"])


async def get_user_chat(
    chats: TelegramChatRepository, user: User, id: int
) -> Telegram_chat:
    chat = await chats.get(id)
    if chat is None or chat.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    return chat


@router.get("")
async def list_chats(user: CurrentUser, session: SessionDep) -> list[ChatOut]:
    chats = await TelegramChatRepository(session).get_by_user(user.id)
    return [ChatOut.model_validate(chat) for chat in chats]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_chat(
    data: ChatCreate, user: CurrentUser, session: SessionDep
) -> ChatOut:
    chats = TelegramChatRepository(session)
    if await chats.get_by_user_and_chat_id(user.id, data.chat_id) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Chat is already added")
    chat = await chats.create(user_id=user.id, chat_id=data.chat_id, title=data.title)
    return ChatOut.model_validate(chat)


@router.get("/{id}")
async def get_chat(id: int, user: CurrentUser, session: SessionDep) -> ChatOut:
    chat = await get_user_chat(TelegramChatRepository(session), user, id)
    return ChatOut.model_validate(chat)


@router.patch("/{id}")
async def update_chat(
    id: int, data: ChatUpdate, user: CurrentUser, session: SessionDep
) -> ChatOut:
    chats = TelegramChatRepository(session)
    chat = await get_user_chat(chats, user, id)
    chat = await chats.update(chat, title=data.title)
    return ChatOut.model_validate(chat)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(id: int, user: CurrentUser, session: SessionDep) -> None:
    """Also deletes the chat's subscriptions."""
    chats = TelegramChatRepository(session)
    await chats.delete(await get_user_chat(chats, user, id))
