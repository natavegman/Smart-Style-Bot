"""
Склейка образов: верх + низ в один коллаж.
Используется в функционале «Собрать лук» (Outfit Visualizer).
"""
import asyncio
import io
import uuid
from pathlib import Path
from typing import Optional

from PIL import Image

from backend.app.core.logger import logger

TEMP_DIR = Path("temp")
TARGET_WIDTH = 800
PADDING = 20


async def create_outfit_collage(top_path: str, bottom_path: str) -> Optional[str]:
    """
    Создаёт коллаж из двух изображений (верх и низ).
    Приводит оба к единой ширине, размещает верх сверху, низ снизу.

    Args:
        top_path: путь к изображению верха
        bottom_path: путь к изображению низа

    Returns:
        Путь к сохранённому файлу temp/outfit_{uuid}.png или None при ошибке.
    """
    def _do_collage() -> Optional[str]:
        top_p = Path(top_path)
        bottom_p = Path(bottom_path)
        if not top_p.exists():
            logger.warning("Файл верха не найден: %s", top_path)
            return None
        if not bottom_p.exists():
            logger.warning("Файл низа не найден: %s", bottom_path)
            return None

        try:
            top_img = Image.open(top_p).convert("RGBA")
        except Exception as e:
            logger.error("Не удалось открыть изображение верха %s: %s", top_path, e)
            return None

        try:
            bottom_img = Image.open(bottom_p).convert("RGBA")
        except Exception as e:
            logger.error("Не удалось открыть изображение низа %s: %s", bottom_path, e)
            return None

        # Приводим к единой ширине (800px), сохраняя пропорции
        def resize_to_width(img: Image.Image, width: int) -> Image.Image:
            w, h = img.size
            if w == width:
                return img
            new_h = int(h * width / w)
            return img.resize((width, new_h), Image.Resampling.LANCZOS)

        top_img = resize_to_width(top_img, TARGET_WIDTH)
        bottom_img = resize_to_width(bottom_img, TARGET_WIDTH)

        # Полотно: белый фон, высота = верх + низ + отступ
        total_height = top_img.height + bottom_img.height + PADDING
        canvas = Image.new("RGB", (TARGET_WIDTH, total_height), (255, 255, 255))

        # Верх: белый фон под RGBA
        top_rgb = Image.new("RGB", top_img.size, (255, 255, 255))
        top_rgb.paste(top_img, mask=top_img.split()[3])
        canvas.paste(top_rgb, (0, 0))

        # Низ: под верхом с отступом
        bottom_rgb = Image.new("RGB", bottom_img.size, (255, 255, 255))
        bottom_rgb.paste(bottom_img, mask=bottom_img.split()[3])
        canvas.paste(bottom_rgb, (0, top_img.height + PADDING))

        # Сохраняем в temp
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
        out_name = f"outfit_{uuid.uuid4().hex[:12]}.png"
        out_path = TEMP_DIR / out_name
        canvas.save(out_path, format="PNG")
        return str(out_path)

    return await asyncio.to_thread(_do_collage)
