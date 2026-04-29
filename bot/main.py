"""
Точка входа Telegram-бота (aiogram 3.x).
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from backend.app.core.config import settings
from backend.app.core.logger import logger
from bot.handlers import start, upload, wardrobe, stylist, profile


async def main() -> None:
    if not settings.bot_token:
        logger.error("BOT_TOKEN не задан. Добавьте в .env: BOT_TOKEN=...")
        raise ValueError("BOT_TOKEN is required")

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    Path("temp").mkdir(exist_ok=True)

    dp.include_router(start.router)
    dp.include_router(wardrobe.router)
    dp.include_router(upload.router)
    dp.include_router(profile.router)
    dp.include_router(stylist.router)

    logger.info("Бот запускается...")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
