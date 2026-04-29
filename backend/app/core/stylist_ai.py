"""
Creative Generation: художественный образ через FLUX image-to-image.
Быстрая «магия» — 10–15 сек, живая картинка в стиле глянцевого журнала.
"""
import os
from pathlib import Path
from typing import Optional

from backend.app.core.config import settings
from backend.app.core.logger import logger

_CREATIVE_AVAILABLE = False
try:
    import fal_client

    _CREATIVE_AVAILABLE = True
except ImportError:
    logger.warning("fal-client не установлен. Creative Generation недоступен.")


# Шаблон для быстрого fallback без Gemini
DEFAULT_CREATIVE_PROMPT = (
    "A professional fashion photoshoot of the person from the photo, "
    "wearing stylish outfit, perfectly styled, 8k resolution, "
    "cinematic lighting, soft neutral background, glossy magazine cover style."
)


async def generate_creative_image(
    human_img_path: str,
    prompt: str,
    strength: float = 0.85,
    acceleration: str = "high",
    num_inference_steps: int = 28,
) -> Optional[str]:
    """
    Генерирует художественный образ через Fal.ai FLUX image-to-image.
    Фото человека + промпт → красивая картинка «как из журнала».

    Args:
        human_img_path: путь к фото человека в полный рост
        prompt: художественное описание образа (от Gemini)
        strength: 0.7–0.95, насколько сохранять исходное фото (0.85 — баланс)
        acceleration: "high" для быстрой генерации (~10–15 сек)
        num_inference_steps: меньше = быстрее (28 при acceleration=high)

    Returns:
        URL готового изображения или None
    """
    if not _CREATIVE_AVAILABLE:
        logger.warning("Creative: fal-client недоступен")
        return None

    if not settings.fal_key:
        logger.warning("Creative: FAL_KEY не задан")
        return None

    os.environ.setdefault("FAL_KEY", settings.fal_key)

    human_path = Path(human_img_path)
    if not human_path.exists():
        logger.warning("Creative: файл не найден: %s", human_img_path)
        return None

    prompt = (prompt or DEFAULT_CREATIVE_PROMPT).strip()[:500]

    try:
        import asyncio

        def _run() -> dict:
            try:
                image_url = fal_client.encode_file(str(human_path))
            except Exception:
                client = fal_client.SyncClient(key=settings.fal_key or None, default_timeout=120)
                image_url = client.upload_file(str(human_path))

            client = fal_client.SyncClient(key=settings.fal_key or None, default_timeout=120)
            return client.run(
                "fal-ai/flux/dev/image-to-image",
                arguments={
                    "image_url": image_url,
                    "prompt": prompt,
                    "strength": strength,
                    "acceleration": acceleration,
                    "num_inference_steps": num_inference_steps,
                },
                timeout=60,
            )

        result = await asyncio.to_thread(_run)

        if result and "images" in result and result["images"]:
            img = result["images"][0]
            if isinstance(img, dict) and img.get("url"):
                return img["url"]
        logger.warning("Creative: неожиданный ответ: %s", result)
        return None

    except Exception as e:
        logger.exception("Creative Generation ошибка: %s", e)
        return None
