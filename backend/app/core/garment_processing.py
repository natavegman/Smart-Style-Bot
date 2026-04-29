"""
Обработка фото одежды: удаление фона (rembg) и умная обрезка по границам объекта.
Основа для этапа «Умные ножницы» и дальнейшего Virtual Try-On.
"""
import io
import os
from pathlib import Path
from typing import Union

from PIL import Image, ImageOps
from rembg import remove

from backend.app.core.logger import logger


def process_garment_as_is(input_path: Union[str, Path], output_path: Union[str, Path], padding: int = 10) -> bool:
    """
    Берет изображение одежды, удаляет фон и аккуратно обрезает
    лишние прозрачные поля, сохраняя исходные пропорции вещи.

    Args:
        input_path: путь к исходному фото
        output_path: путь для сохранения результата (PNG с прозрачностью)
        padding: отступ в пикселях вокруг объекта (0 = без отступов)

    Returns:
        True при успехе, False при ошибке или пустом результате.
    """
    input_path = Path(input_path)
    output_path = Path(output_path)

    if not input_path.exists():
        raise FileNotFoundError(f"Файл не найден: {input_path}")

    logger.info(f"🧵 Начало обработки вещи: {input_path}")

    try:
        with open(input_path, "rb") as f:
            input_image_bytes = f.read()

        output_image_bytes = remove(input_image_bytes)
        img = Image.open(io.BytesIO(output_image_bytes)).convert("RGBA")

        bbox = img.getbbox()
        if not bbox:
            logger.warning("⚠️ Не удалось найти объект на изображении после удаления фона.")
            return False

        img_cropped = img.crop(bbox)
        if padding > 0:
            img_cropped = ImageOps.expand(img_cropped, border=padding, fill=(0, 0, 0, 0))

        output_path.parent.mkdir(parents=True, exist_ok=True)
        img_cropped.save(output_path, format="PNG")
        logger.info(f"✅ Успешно сохранено: {output_path}")
        return True

    except Exception as e:
        logger.error(f"❌ Ошибка обработки {input_path}: {e}")
        return False


def process_garment_from_bytes(input_bytes: bytes, output_path: Union[str, Path], padding: int = 10) -> bool:
    """
    То же, что process_garment_as_is, но на вход принимает байты изображения
    (удобно для API: загруженный файл в памяти).
    """
    output_path = Path(output_path)
    try:
        output_image_bytes = remove(input_bytes)
        img = Image.open(io.BytesIO(output_image_bytes)).convert("RGBA")
        bbox = img.getbbox()
        if not bbox:
            logger.warning("Не удалось найти объект на изображении после удаления фона (from_bytes).")
            return False
        img_cropped = img.crop(bbox)
        if padding > 0:
            img_cropped = ImageOps.expand(img_cropped, border=padding, fill=(0, 0, 0, 0))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        img_cropped.save(output_path, format="PNG")
        logger.info(f"✅ Успешно сохранено (from_bytes): {output_path}")
        return True
    except Exception as e:
        logger.error(f"❌ Ошибка обработки (from_bytes): {e}")
        return False
