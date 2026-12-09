from datetime import timedelta

from fastapi import APIRouter, HTTPException, status

from .....config import settings
from .....models import Telegram_chat, User
from .....repositories import ChatLinkCodeRepository, TelegramChatRepository
from ...deps import CurrentUser, SessionDep
from .schemes import ChatLinkOut, ChatOut, ChatUpdate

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


@router.post("/link", status_code=status.HTTP_201_CREATED)
async def create_chat_link(user: CurrentUser, session: SessionDep) -> ChatLinkOut:
    """Issues a one-time code to link a Telegram chat through the bot.

    Chats cannot be added by id: only the bot knows for sure which chat a
    message came from, so the owner of the chat has to send it the code.
    """
    link = await ChatLinkCodeRepository(session).create(
        user_id=user.id,
        ttl=timedelta(minutes=settings.chat_link_code_ttl_minutes),
    )
    bot_url = f"https://t.me/{settings.telegram_bot_username}"
    return ChatLinkOut(
        code=link.code,
        private_chat_url=f"{bot_url}?start={link.code}",
        group_chat_url=f"{bot_url}?startgroup={link.code}",
        command=f"/start@{settings.telegram_bot_username} {link.code}",
        expires_at=link.expires_at,
    )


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
