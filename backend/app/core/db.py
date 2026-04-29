"""
Асинхронное подключение к PostgreSQL (SQLAlchemy 2.0 Async, asyncpg).
"""
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from backend.app.core.config import settings

# AsyncEngine
engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    echo=False,  # True для отладки SQL
)

# Фабрика асинхронных сессий
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)
async_session_maker = AsyncSessionLocal  # алиас для обратной совместимости


class Base(DeclarativeBase):
    """Базовый класс для моделей SQLAlchemy."""

    pass


async def init_db() -> None:
    """Создать все таблицы (для тестов). В проде используй Alembic."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency-генератор сессий для FastAPI Depends().
    Использование: @app.get("/") async def handler(db: AsyncSession = Depends(get_db))
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
