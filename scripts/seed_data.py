"""
Скрипт наполнения БД тестовыми данными (асинхронный).
Запуск из корня проекта: python scripts/seed_data.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from backend.app.core.db import AsyncSessionLocal
from backend.app.core.logger import logger
from backend.app.models.user import User
from backend.app.models.garment import Garment


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        try:
            result = await session.execute(select(User).where(User.telegram_id == 8519963690))
            existing_user = result.scalars().one_or_none()

            if existing_user:
                logger.info("Пользователь с telegram_id=8519963690 уже существует, пропуск.")
                return

            user = User(
                telegram_id=8519963690,
                username="Test User",
                height=160,
                weight=65.0,
                chest=98,
                waist=81,
                hips=108,
                clothing_size="M",
            )
            session.add(user)
            await session.flush()

            garment = Garment(
                user_id=user.id,
                image_path="processed_wardrobe_v2/sweater_striped_clean.png",
                category="sweater",
            )
            session.add(garment)
            await session.commit()

            logger.info("Пользователь создан: %s", user)
            logger.info("Вещь добавлена: %s", garment)

        except Exception as e:
            await session.rollback()
            logger.error("Ошибка при наполнении данных: %s", e)
            raise


if __name__ == "__main__":
    logger.info("Запуск seed_data...")
    asyncio.run(seed())
    logger.info("seed_data завершён.")
