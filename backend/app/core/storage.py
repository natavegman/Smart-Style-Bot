"""
Локальное хранилище файлов: users/{user_id}/garments/{garment_id}/ и users/{user_id}/full_body.png.
Все пути возвращаются относительными к storage_root для переносимости.
"""
from pathlib import Path
from typing import BinaryIO

from backend.app.config import settings


def get_storage_root() -> Path:
    return settings.storage_root


def user_dir(user_id: int) -> Path:
    """Папка пользователя: storage/users/{user_id}/"""
    return get_storage_root() / "users" / str(user_id)


def garment_dir(user_id: int, garment_id: int) -> Path:
    """Папка вещи: storage/users/{user_id}/garments/{garment_id}/"""
    return user_dir(user_id) / "garments" / str(garment_id)


def full_body_path(user_id: int, filename: str = "full_body.png") -> Path:
    """Полный путь к файлу фото в полный рост."""
    return user_dir(user_id) / filename


def profile_image_path(user_id: int) -> Path:
    """Путь к фото профиля для VTO (примерка)."""
    return user_dir(user_id) / "profile.png"


def relative_path(absolute_path: Path) -> str:
    """Путь относительно storage_root для сохранения в БД."""
    root = get_storage_root().resolve()
    path = absolute_path.resolve()
    if not str(path).startswith(str(root)):
        raise ValueError(f"Path {path} is not under storage root {root}")
    return str(path.relative_to(root))


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_garment_original(user_id: int, garment_id: int, stream: BinaryIO, filename: str = "original.png") -> str:
    """
    Сохранить исходное фото вещи. Возвращает относительный путь для БД.
    """
    d = ensure_dir(garment_dir(user_id, garment_id))
    file_path = d / filename
    with open(file_path, "wb") as f:
        f.write(stream.read())
    return relative_path(file_path)


def save_garment_processed(user_id: int, garment_id: int, stream: BinaryIO, filename: str = "processed.png") -> str:
    """
    Сохранить обработанное (без фона) фото вещи. Возвращает относительный путь для БД.
    """
    d = garment_dir(user_id, garment_id)
    if not d.exists():
        ensure_dir(d)
    file_path = d / filename
    with open(file_path, "wb") as f:
        f.write(stream.read())
    return relative_path(file_path)


def get_absolute_path(relative_path_str: str) -> Path:
    """Восстановить абсолютный путь по значению из БД."""
    return get_storage_root() / relative_path_str


def save_profile_image(user_id: int, file_path: Path) -> str:
    """
    Сохранить фото профиля для VTO. file_path — путь к загруженному файлу.
    Возвращает относительный путь для БД.
    """
    ensure_dir(user_dir(user_id))
    dest = profile_image_path(user_id)
    dest.write_bytes(file_path.read_bytes())
    return relative_path(dest)
