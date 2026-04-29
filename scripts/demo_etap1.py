"""
Демо Этапа 1 (async): создать пользователя и вещь.
Запуск (из корня проекта, после миграций):
  python scripts/demo_etap1.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app.core.db import async_session_maker, init_db
from backend.app.repositories import UserRepository, GarmentRepository


async def main():
    async with async_session_maker() as db:
        user_repo = UserRepository(db)
        garment_repo = GarmentRepository(db)

        user = await user_repo.create(telegram_id=123456789, username="demo_user")
        print(f"Создан пользователь: {user}")

        garment = await garment_repo.create(
            user.id,
            image_path="users/1/garments/1/processed.png",
            category="top",
        )
        print(f"Добавлена вещь: {garment}")

        loaded = await user_repo.get_by_telegram_id(123456789)
        print(f"Загружен по telegram_id: {loaded}")

    print("\nЭтап 1 демо (async) завершён.")


if __name__ == "__main__":
    asyncio.run(main())
