"""
Конфигурация приложения из переменных окружения (pydantic-settings).
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Telegram Bot
    bot_token: str = ""

    # Google Gemini
    gemini_api_key: str = ""
    # Vertex AI (обход geo-ограничений: запросы идут через регион GCP, а не с твоего IP)
    gemini_use_vertex_ai: bool = False
    gemini_project_id: str = ""
    gemini_location: str = "us-central1"

    # Fal.ai (Virtual Try-On)
    fal_key: str = ""
    # Модель VTO: "idm-vton" (по умолчанию) или "kolors" (быстрее)
    fal_vto_model: str = "idm-vton"

    # PostgreSQL: для async используй postgresql+asyncpg://user:pass@host:5432/db
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/smartstyle_db"
    storage_path: str = "storage"

    @property
    def storage_root(self) -> Path:
        """Абсолютный путь к корню хранилища."""
        p = Path(self.storage_path)
        if not p.is_absolute():
            p = Path(__file__).resolve().parent.parent.parent / p
        return p


settings = Settings()
