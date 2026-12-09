import asyncio
import logging

from aiogram import Bot, Dispatcher, Router
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import LinkPreviewOptions, Message

from ..config import settings
from .worker import run_worker

logger = logging.getLogger(__name__)

bot = Bot(token=settings.telegram_bot_token)

router = Router()


@router.message(CommandStart())
async def start(message: Message):
    if message.from_user is None:
        return
    logger.info("/start from user %s", message.from_user.id)
    await message.answer(f"Your id: {message.from_user.id}")


async def deliver_message(chat_id: int, text: str) -> None:
    await bot.send_message(
        chat_id=chat_id,
        text=text,
        parse_mode=ParseMode.HTML,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def main():
    dp = Dispatcher()
    dp.include_router(router)
    await asyncio.gather(dp.start_polling(bot), run_worker())
