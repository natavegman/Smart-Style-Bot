"""
Fashion-образ через Fal.ai FLUX Inpainting.
Маска: лицо (верхняя часть) — сохраняем, тело — перерисовываем с новой одеждой по промпту.
fal-ai/flux-general/inpainting: image_url, mask_url, prompt, strength 0.85–0.9.
"""
import os
import asyncio
import tempfile
from pathlib import Path
from typing import Optional

from backend.app.core.config import settings
from backend.app.core.logger import logger

_FAL_AVAILABLE = False
try:
    import fal_client
    _FAL_AVAILABLE = True
except ImportError:
    logger.warning("fal-client не установлен. pip install fal-client")

# Маска: верхняя доля фото = лицо (чёрное, не трогаем), остальное = тело (белое, inpainting)
FACE_FRACTION = 0.25  # Верхние 25% — голова/лицо
INPAINT_STRENGTH = 0.75  # полная маска — сохраняем анатомию
INPAINT_STRENGTH_LAYERED = 0.85  # послойная примерка: малая область, больше деталей ткани
MASK_BLUR_RADIUS = 20  # GaussianBlur по краю маски
INPAINT_GUIDANCE_SCALE = 3.5  # баланс следования промпту
INPAINT_STEPS = 28
INPAINT_TIMEOUT = 90
# Размеры кратны 16 — устраняет tensor size mismatch на Fal
TARGET_MAX_SIDE = 1024
MULTIPLE = 16
# Послойные маски: только торс или только ноги
TOP_MASK_Y_START = 0.20   # от 20% высоты
TOP_MASK_Y_END = 0.60     # до 60%
BOTTOM_MASK_Y_START = 0.55  # от 55%
BOTTOM_MASK_Y_END = 0.95   # до 95%


def _resize_to_multiple_of_16(image_path: str) -> Optional[str]:
    """
    Ресайз фото до размеров, кратных 16 (например 768x1024). Возвращает путь к временному файлу.
    Одинаковые размеры у фото и маски обязательны для API.
    """
    try:
        from PIL import Image

        img = Image.open(image_path).convert("RGB")
        w, h = img.size
        scale = TARGET_MAX_SIDE / float(max(w, h)) if max(w, h) > TARGET_MAX_SIDE else 1.0
        w2 = int(w * scale)
        h2 = int(h * scale)
        w2 = max(MULTIPLE, (w2 // MULTIPLE) * MULTIPLE)
        h2 = max(MULTIPLE, (h2 // MULTIPLE) * MULTIPLE)
        img = img.resize((w2, h2), Image.Resampling.LANCZOS)
        fd = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        img.save(fd.name)
        return fd.name
    except Exception as e:
        logger.warning("Resize to mult16: %s", e)
        return None


def _create_body_mask(image_path: str) -> Optional[str]:
    """
    Создаёт маску: чёрное = голова (сохраняем), белое = тело (inpainting).
    Размытие края (GaussianBlur) убирает «эффект оторванной головы».
    """
    return _create_layer_mask(image_path, "full")


def _create_top_mask(image_path: str) -> Optional[str]:
    """
    Маска только для верха: белое = торс (20%–60% высоты), остальное чёрное.
    Ноги и голова остаются нетронутыми.
    """
    return _create_layer_mask(image_path, "top")


def _create_bottom_mask(image_path: str) -> Optional[str]:
    """
    Маска только для низа: белое = ноги (55%–95% высоты), остальное чёрное.
    Торс и голова остаются нетронутыми.
    """
    return _create_layer_mask(image_path, "bottom")


def _create_layer_mask(image_path: str, layer: str) -> Optional[str]:
    """
    Общая логика масок. layer: "full" | "top" | "bottom".
    Чёрное = не менять, белое = inpainting.
    """
    try:
        from PIL import Image, ImageFilter

        img = Image.open(image_path).convert("RGB")
        w, h = img.size
        mask = Image.new("L", (w, h), 0)
        if layer == "full":
            top_h = int(h * FACE_FRACTION)
            body = Image.new("L", (w, h - top_h), 255)
            mask.paste(body, (0, top_h))
        elif layer == "top":
            y0 = int(h * TOP_MASK_Y_START)
            y1 = int(h * TOP_MASK_Y_END)
            region = Image.new("L", (w, y1 - y0), 255)
            mask.paste(region, (0, y0))
        elif layer == "bottom":
            y0 = int(h * BOTTOM_MASK_Y_START)
            y1 = int(h * BOTTOM_MASK_Y_END)
            region = Image.new("L", (w, y1 - y0), 255)
            mask.paste(region, (0, y0))
        else:
            return None
        mask = mask.filter(ImageFilter.GaussianBlur(radius=MASK_BLUR_RADIUS))
        fd = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        mask.save(fd.name)
        return fd.name
    except Exception as e:
        logger.warning("Создание маски (%s): %s", layer, e)
        return None


# Категории гардероба → слой для маски (для автоматического выбора при примерке из шкафа)
CATEGORY_TO_LAYER = {
    "top": "top",
    "shirt": "top",
    "t-shirt": "top",
    "sweater": "top",
    "hoodie": "top",
    "blouse": "top",
    "jacket": "top",
    "outerwear": "top",
    "bottom": "bottom",
    "jeans": "bottom",
    "pants": "bottom",
    "skirt": "bottom",
    "shorts": "bottom",
    "trousers": "bottom",
}


def get_mask_layer_for_category(category: Optional[str]) -> str:
    """Возвращает 'top', 'bottom' или 'full' по категории вещи."""
    if not category:
        return "full"
    key = (category or "").strip().lower()
    return CATEGORY_TO_LAYER.get(key, "full")


async def generate_fashion_image(
    human_img_path: str,
    prompt: str,
    strength: float = INPAINT_STRENGTH,
    num_inference_steps: int = INPAINT_STEPS,
    top_garment_path: Optional[str] = None,
    bottom_garment_path: Optional[str] = None,
    mask_layer: Optional[str] = None,
) -> Optional[str]:
    """
    Генерирует Fashion-образ через fal-ai/flux-general/inpainting.
    mask_layer: "full" (тело от шеи), "top" (только торс 20–60%), "bottom" (только ноги 55–95%).
    Для top/bottom используется strength 0.85 (малая область → детали ткани).
    """
    if not _FAL_AVAILABLE:
        logger.warning("Fashion: fal-client недоступен")
        return None

    if not settings.fal_key:
        logger.warning("Fashion: FAL_KEY не задан в .env")
        return None

    os.environ.setdefault("FAL_KEY", settings.fal_key)

    human_path = Path(human_img_path)
    if not human_path.exists():
        logger.warning("Fashion: файл не найден: %s", human_img_path)
        return None

    prompt = (prompt or "").strip()[:650]
    if not prompt:
        logger.warning("Fashion: пустой промпт")
        return None

    layer = (mask_layer or "full").lower()
    if layer not in ("full", "top", "bottom"):
        layer = "full"
    use_strength = INPAINT_STRENGTH_LAYERED if layer in ("top", "bottom") else strength

    # Фикс размеров: фото и маска одного размера, кратного 16
    resized_path = _resize_to_multiple_of_16(str(human_path))
    if not resized_path:
        resized_path = str(human_path)
    if layer == "top":
        mask_path = _create_top_mask(resized_path)
    elif layer == "bottom":
        mask_path = _create_bottom_mask(resized_path)
    else:
        mask_path = _create_body_mask(resized_path)
    if not mask_path:
        if resized_path != str(human_path) and os.path.exists(resized_path):
            try:
                os.remove(resized_path)
            except OSError:
                pass
        logger.warning("Fashion: не удалось создать маску")
        return None

    try:
        def _run() -> dict:
            client = fal_client.SyncClient(key=settings.fal_key or None, default_timeout=INPAINT_TIMEOUT)
            try:
                image_url = fal_client.encode_file(resized_path)
                mask_url = fal_client.encode_file(mask_path)
            except Exception:
                image_url = client.upload_file(resized_path)
                mask_url = client.upload_file(mask_path)

            args = {
                "image_url": image_url,
                "mask_url": mask_url,
                "prompt": prompt,
                "strength": min(0.95, max(0.7, use_strength)),
                "num_inference_steps": num_inference_steps,
                "guidance_scale": INPAINT_GUIDANCE_SCALE,
                "negative_prompt": "deformed, ugly, extra limbs, bad anatomy, blurry, distorted fabric, low resolution",
            }
            return client.run(
                "fal-ai/flux-general/inpainting",
                arguments=args,
                timeout=INPAINT_TIMEOUT,
            )

        result = await asyncio.to_thread(_run)

        if result and "images" in result and result["images"]:
            img = result["images"][0]
            if isinstance(img, dict) and img.get("url"):
                return img["url"]
        logger.warning("Fashion: неожиданный ответ: %s", result)
        return None

    except Exception as e:
        logger.exception("Fashion образ (inpainting) ошибка: %s", e)
        return None
    finally:
        if mask_path and os.path.exists(mask_path):
            try:
                os.remove(mask_path)
            except OSError:
                pass
        if resized_path and resized_path != str(human_path) and os.path.exists(resized_path):
            try:
                os.remove(resized_path)
            except OSError:
                pass
