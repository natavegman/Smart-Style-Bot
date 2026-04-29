"""
Подключение к PostgreSQL — реэкспорт из core.db (async).
Для FastAPI: from backend.app.core.db import get_db, async_session_maker.
"""
from backend.app.core.db import (
    Base,
    async_session_maker,
    engine,
    get_db,
    init_db,
)

__all__ = ["Base", "engine", "async_session_maker", "get_db", "init_db"]
