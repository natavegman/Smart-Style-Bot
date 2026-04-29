"""
Интеграция с Google Gemini 1.5 Flash для умного подбора одежды.
Использует новый SDK: google-genai (google.genai).
"""
import asyncio
import io
import json
import random
import re
import time
from typing import Optional

from PIL import Image

from backend.app.core.config import settings
from backend.app.core.logger import logger

_GEMINI_AVAILABLE = False
_client = None

try:
    import os
    from google import genai
    from google.genai import types as genai_types

    if settings.gemini_use_vertex_ai and settings.gemini_project_id:
        # Vertex AI: требует ADC (gcloud auth application-default login), НЕ API ключ
        os.environ.setdefault("GOOGLE_CLOUD_PROJECT", settings.gemini_project_id)
        os.environ.setdefault("GOOGLE_CLOUD_LOCATION", settings.gemini_location)
        _client = genai.Client(vertexai=True)
        _GEMINI_AVAILABLE = True
        logger.info("Gemini: Vertex AI (ADC), регион %s", settings.gemini_location)
    elif settings.gemini_api_key:
        # Google AI: API ключ (ограничения по региону по IP)
        _client = genai.Client(api_key=settings.gemini_api_key)
        _GEMINI_AVAILABLE = True
    else:
        genai_types = None
except Exception as e:
    logger.warning("Gemini API недоступен: %s", e)
    genai_types = None

MAX_TOPS = 2
MAX_BOTTOMS = 2


def _load_image(path: str) -> Optional[Image.Image]:
    """Загружает изображение через PIL."""
    try:
        return Image.open(path).convert("RGB")
    except Exception as e:
        logger.warning("Не удалось загрузить изображение %s: %s", path, e)
        return None


def _image_to_jpeg_bytes(img: Image.Image) -> bytes:
    """Конвертирует PIL Image в JPEG bytes."""
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _parse_json_from_response(text: str) -> Optional[dict]:
    """Извлекает JSON из ответа модели (может быть в markdown блоке)."""
    text = text.strip()
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if match:
        text = match.group(1).strip()
    text = " ".join(text.split())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        try:
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(text[start:end])
        except json.JSONDecodeError:
            pass
    return None


def _get_best_outfit_sync(
    tops_paths: list[str], bottoms_paths: list[str]
) -> Optional[dict]:
    """
    Синхронный вызов Gemini (google.genai): выбирает лучшую пару верх+низ.
    Возвращает {"top_path": str, "bottom_path": str, "reason": str} или None.
    """
    if not _GEMINI_AVAILABLE or not _client or not genai_types or not tops_paths or not bottoms_paths:
        return None

    tops_sample = list(tops_paths)[:MAX_TOPS]
    bottoms_sample = list(bottoms_paths)[:MAX_BOTTOMS]

    images = []
    for i, p in enumerate(tops_sample):
        img = _load_image(p)
        if img:
            images.append(("top", i, p, img))
    for i, p in enumerate(bottoms_sample):
        img = _load_image(p)
        if img:
            images.append(("bottom", i, p, img))

    if not images:
        return None

    top_count = sum(1 for t, _, _, _ in images if t == "top")

    parts_desc = []
    for idx, (tag, _, _, _) in enumerate(images):
        label = "Top (верх)" if tag == "top" else "Bottom (низ)"
        parts_desc.append(f"Image {idx}: {label}")

    prompt = (
        "Ты профессиональный стилист. У меня есть фото одежды в таком порядке:\n"
        + "\n".join(parts_desc)
        + "\n\n"
        "Картинки 0.." + str(top_count - 1) + " — верхи, "
        + str(top_count) + ".." + str(len(images) - 1) + " — низы. "
        "Выбери ОДНУ лучшую пару (1 верх + 1 низ) для стильного образа. "
        "Верни JSON: {\"top_index\": N, \"bottom_index\": M, \"reason\": \"текст\"}. "
        "top_index — номер картинки верха (0.." + str(top_count - 1) + "), "
        "bottom_index — номер картинки низа (" + str(top_count) + ".." + str(len(images) - 1) + "). "
        "reason — краткий комментарий на русском."
    )

    parts = [genai_types.Part(text=prompt)]
    for _, _, _, img in images:
        parts.append(
            genai_types.Part(
                inline_data=genai_types.Blob(
                    mime_type="image/jpeg",
                    data=_image_to_jpeg_bytes(img),
                )
            )
        )

    last_error = None
    for attempt in range(2):
        try:
            response = _client.models.generate_content(
                model="gemini-2.0-flash",
                contents=[genai_types.Content(role="user", parts=parts)],
            )
            if not response or not response.candidates:
                return None
            text = response.text
            if not text:
                return None

            data = _parse_json_from_response(text)
            if not data:
                return None

            top_idx = data.get("top_index", 0)
            bottom_idx = data.get("bottom_index", top_count)
            reason = data.get("reason", "Стильная комбинация.")

            if top_idx < 0 or top_idx >= top_count:
                top_idx = 0
            if bottom_idx < top_count or bottom_idx >= len(images):
                bottom_idx = top_count

            top_path = images[top_idx][2]
            bottom_path = images[bottom_idx][2]

            return {"top_path": top_path, "bottom_path": bottom_path, "reason": reason}
        except Exception as e:
            last_error = e
            err_str = str(e)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                if attempt == 0:
                    logger.info("Квота Gemini исчерпана, повтор через 6 с...")
                    time.sleep(6)
                else:
                    logger.info("Квота Gemini исчерпана, используем случайный выбор.")
                continue
            if "location is not supported" in err_str or "FAILED_PRECONDITION" in err_str:
                logger.info("Gemini недоступен в этом регионе, используем случайный выбор.")
                return None
            if "401" in err_str or "UNAUTHENTICATED" in err_str or "API keys are not supported" in err_str:
                logger.info(
                    "Vertex AI требует ADC. Выполни: gcloud auth application-default login. "
                    "Или отключи Vertex: GEMINI_USE_VERTEX_AI=false. Используем случайный выбор."
                )
                return None
            logger.warning("Ошибка Gemini get_best_outfit: %s", e)
            return None
    return None


def _get_garment_description_sync(image_path: str, category: str) -> Optional[str]:
    """
    Gemini: короткое техническое описание вещи на английском для VTO.
    Например: "striped knit sweater, oversized fit, turtleneck"
    """
    if not _GEMINI_AVAILABLE or not _client or not genai_types:
        return None

    img = _load_image(image_path)
    if not img:
        return None

    prompt = (
        "Describe this piece of clothing in 1 short phrase in English for a virtual try-on model. "
        "Include: garment type, fit (e.g. oversized, fitted), notable details (sleeves, neckline, texture). "
        "Example: 'striped knit sweater, oversized fit, turtleneck' or 'full length dark denim jeans, straight leg'. "
        "Category hint: " + (category or "clothing") + ". Reply with ONLY the description, no quotes, no extra text."
    )

    try:
        response = _client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[
                genai_types.Content(
                    role="user",
                    parts=[
                        genai_types.Part(text=prompt),
                        genai_types.Part(
                            inline_data=genai_types.Blob(
                                mime_type="image/jpeg",
                                data=_image_to_jpeg_bytes(img),
                            )
                        ),
                    ],
                )
            ],
        )
        if response and response.text:
            return response.text.strip()[:200]  # ограничение длины
    except Exception as e:
        logger.warning("Gemini get_garment_description: %s", e)
    return None


async def get_garment_description(image_path: str, category: str) -> Optional[str]:
    """Асинхронно получить описание вещи от Gemini."""
    return await asyncio.to_thread(_get_garment_description_sync, image_path, category)


# Допустимые категории для fal-ai/idm-vton
GARMENT_VISION_CATEGORIES = ("upper_body", "lower_body", "dresses")


def analyze_garment_vision(image_path: str) -> dict:
    """
    Анализ вещи через Gemini Vision для VTO.
    Возвращает словарь с ключами category и description.
    При ошибке или невалидном JSON — фолбэк: upper_body, "casual garment".
    """
    fallback = {"category": "upper_body", "description": "casual garment"}
    if not _GEMINI_AVAILABLE or not _client or not genai_types:
        logger.warning("Gemini недоступен, используем фолбэк для analyze_garment_vision")
        return fallback

    img = _load_image(image_path)
    if not img:
        logger.warning("Не удалось загрузить изображение для анализа: %s", image_path)
        return fallback

    prompt = (
        "Analyze this clothing item. Return ONLY a valid JSON with two keys: "
        "'category' (must be exactly one of: 'upper_body', 'lower_body', 'dresses') and "
        "'description' (a detailed, exact visual description in English, including sleeve length, neckline, pattern, color, and fabric type, "
        "e.g., 'long sleeve turtleneck sweater with horizontal beige and brown stripes')."
    )
    try:
        response = _client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[
                genai_types.Content(
                    role="user",
                    parts=[
                        genai_types.Part(text=prompt),
                        genai_types.Part(
                            inline_data=genai_types.Blob(
                                mime_type="image/jpeg",
                                data=_image_to_jpeg_bytes(img),
                            )
                        ),
                    ],
                )
            ],
        )
        if not response or not response.text:
            return fallback
        text = response.text.strip()
        data = _parse_json_from_response(text)
        if not data or not isinstance(data, dict):
            return fallback
        category = (data.get("category") or "").strip().lower()
        if category not in GARMENT_VISION_CATEGORIES:
            category = "upper_body"
        description = (data.get("description") or "").strip()
        if not description:
            description = "casual garment"
        return {"category": category, "description": description[:200]}
    except Exception as e:
        logger.warning("Ошибка analyze_garment_vision: %s", e)
        return fallback


def _get_fashion_prompt_sync(
    human_img_path: str,
    top_img_path: str,
    bottom_img_path: str,
    layer: Optional[str] = None,
) -> Optional[str]:
    """
    Gemini анализирует фото и вещи. layer: None (full), "top", "bottom" — для послойной примерки.
    """
    if not _GEMINI_AVAILABLE or not _client or not genai_types:
        return None

    human_img = _load_image(human_img_path)
    top_img = _load_image(top_img_path)
    bottom_img = _load_image(bottom_img_path)
    if not human_img:
        return None

    layer = (layer or "").lower()
    if layer == "top":
        prompt = (
            "You are a fashion stylist. Look at image 1 (person) and image 2 (TOP garment only).\n\n"
            "Describe ONLY the TOP the person is wearing: colors, pattern, material, fit (e.g. oversized sweater, striped). "
            "One short sentence in English. Example: 'Woman wearing a navy and cream striped knit sweater, relaxed fit.' "
            "Do NOT mention bottom or legs. Reply with ONLY the sentence, no quotes."
        )
    elif layer == "bottom":
        prompt = (
            "You are a fashion stylist. Look at image 1 (person) and image 2 (BOTTOM garment only).\n\n"
            "Describe ONLY the BOTTOM the person is wearing: colors, pattern, material, fit (e.g. high-waist jeans, wide leg). "
            "One short sentence in English. Example: 'Woman wearing high-waist wide-leg trousers, same pose.' "
            "Do NOT mention top or torso. Reply with ONLY the sentence, no quotes."
        )
    else:
        prompt = (
            "You are a fashion stylist. Look at these 3 images: 1) full-body person, 2) top garment, 3) bottom garment.\n\n"
            "Describe the OUTFIT in English as a structured list (one line per item), then one short sentence.\n\n"
            "Format:\n"
            "Colors: [exact colors of top and bottom].\n"
            "Pattern: [stripes, solid, print, etc.].\n"
            "Material: [knit, denim, cotton, etc.].\n"
            "Fit: [oversized, slim, relaxed, high-waist, wide leg, etc.].\n"
            "Then: One sentence like 'Woman wearing [top] and [bottom], same pose, realistic fabric.'\n\n"
            "Focus on fabric texture and clothing only. Do NOT describe background or lighting. "
            "Reply with ONLY this structured text, no quotes. Keep it concise (under 100 words)."
        )

    parts = [
        genai_types.Part(text=prompt),
        genai_types.Part(
            inline_data=genai_types.Blob(
                mime_type="image/jpeg",
                data=_image_to_jpeg_bytes(human_img),
            )
        ),
    ]
    if layer == "top" and top_img:
        parts.append(
            genai_types.Part(
                inline_data=genai_types.Blob(
                    mime_type="image/jpeg",
                    data=_image_to_jpeg_bytes(top_img),
                )
            )
        )
    elif layer == "bottom" and bottom_img:
        parts.append(
            genai_types.Part(
                inline_data=genai_types.Blob(
                    mime_type="image/jpeg",
                    data=_image_to_jpeg_bytes(bottom_img),
                )
            )
        )
    elif not layer or layer == "full":
        if top_img:
            parts.append(
                genai_types.Part(
                    inline_data=genai_types.Blob(
                        mime_type="image/jpeg",
                        data=_image_to_jpeg_bytes(top_img),
                    )
                )
            )
        if bottom_img:
            parts.append(
                genai_types.Part(
                    inline_data=genai_types.Blob(
                        mime_type="image/jpeg",
                        data=_image_to_jpeg_bytes(bottom_img),
                    )
                )
            )

    try:
        response = _client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[genai_types.Content(role="user", parts=parts)],
        )
        if response and response.text:
            return response.text.strip()[:500]
    except Exception as e:
        logger.warning("Gemini get_fashion_prompt: %s", e)
    return None


async def get_fashion_prompt(
    human_img_path: str,
    top_img_path: str,
    bottom_img_path: str,
    layer: Optional[str] = None,
) -> Optional[str]:
    """Промпт для Fashion-образа. layer: None (full), 'top', 'bottom' — для послойной примерки."""
    return await asyncio.to_thread(
        _get_fashion_prompt_sync,
        human_img_path,
        top_img_path,
        bottom_img_path,
        layer,
    )


def _get_creative_prompt_sync(
    human_img_path: str,
    top_img_path: str,
    bottom_img_path: str,
) -> Optional[str]:
    """
    Gemini: идеальный кадр из глянцевого журнала.
    Простой художественный промпт для FLUX image-to-image.
    """
    if not _GEMINI_AVAILABLE or not _client or not genai_types:
        return None

    human_img = _load_image(human_img_path)
    top_img = _load_image(top_img_path)
    bottom_img = _load_image(bottom_img_path)
    if not human_img:
        return None

    parts = [
        genai_types.Part(text=(
            "You are a fashion magazine art director. Look at these images:\n"
            "1) A person's full-body photo\n"
            "2) A top garment (shirt, sweater, etc.)\n"
            "3) A bottom garment (pants, skirt, etc.)\n\n"
            "Describe the IDEAL glossy magazine cover shot: this person wearing this outfit, "
            "professional fashion photoshoot, cinematic lighting, soft background, 8k, stunning. "
            "One vivid sentence in English. No quotes."
        )),
        genai_types.Part(inline_data=genai_types.Blob(mime_type="image/jpeg", data=_image_to_jpeg_bytes(human_img))),
    ]
    if top_img:
        parts.append(genai_types.Part(inline_data=genai_types.Blob(mime_type="image/jpeg", data=_image_to_jpeg_bytes(top_img))))
    if bottom_img:
        parts.append(genai_types.Part(inline_data=genai_types.Blob(mime_type="image/jpeg", data=_image_to_jpeg_bytes(bottom_img))))

    try:
        response = _client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[genai_types.Content(role="user", parts=parts)],
        )
        if response and response.text:
            return response.text.strip()[:400]
    except Exception as e:
        logger.warning("Gemini get_creative_prompt: %s", e)
    return None


async def get_creative_prompt(
    human_img_path: str,
    top_img_path: str,
    bottom_img_path: str,
) -> Optional[str]:
    """Промпт для художественного образа: идеальный кадр из журнала."""
    return await asyncio.to_thread(
        _get_creative_prompt_sync,
        human_img_path,
        top_img_path,
        bottom_img_path,
    )


async def get_best_outfit(
    tops_paths: list[str], bottoms_paths: list[str]
) -> Optional[dict]:
    """
    Асинхронно выбирает лучшую пару верх+низ через Gemini.
    Возвращает {"top_path": str, "bottom_path": str, "reason": str} или None.
    """
    if not tops_paths or not bottoms_paths:
        return None

    tops_sample = random.sample(tops_paths, min(len(tops_paths), MAX_TOPS))
    bottoms_sample = random.sample(bottoms_paths, min(len(bottoms_paths), MAX_BOTTOMS))

    return await asyncio.to_thread(
        _get_best_outfit_sync, tops_sample, bottoms_sample
    )


SYSTEM_PROMPT_STYLIST = """Ты — профессиональный fashion-стилист. Твоя задача — собрать стильный образ из предложенного гардероба клиента для указанного повода.

Выбери вещи так, чтобы они сочетались по стилю и цвету. ОБЯЗАТЕЛЬНО выбери один верх (upper_body) и один низ (lower_body), либо одно платье (dresses).

Верни ответ СТРОГО в формате валидного JSON:
{"selected_ids": [список ID выбранных вещей], "advice": "Твой детальный совет на русском языке (почему ты выбрал эти вещи, как их стилизовать, какую обувь добавить)."}
"""


def _fallback_outfit_advice(wardrobe_items: list[dict]) -> dict:
    """Фолбэк: первые попавшиеся верх и низ (или одно платье), стандартный совет."""
    upper_ids = []
    lower_ids = []
    dress_ids = []
    for item in wardrobe_items:
        c = (item.get("category") or "").lower()
        iid = item.get("id")
        if iid is None:
            continue
        if "upper" in c or "top" in c or c in ("top", "shirt", "sweater", "hoodie", "blouse", "jacket", "outerwear"):
            upper_ids.append(iid)
        elif "lower" in c or "bottom" in c or c in ("bottom", "jeans", "pants", "skirt", "shorts", "trousers"):
            lower_ids.append(iid)
        elif "dress" in c or c == "dresses":
            dress_ids.append(iid)

    if dress_ids:
        selected_ids = [dress_ids[0]]
    elif upper_ids and lower_ids:
        selected_ids = [upper_ids[0], lower_ids[0]]
    elif wardrobe_items:
        selected_ids = [w.get("id") for w in wardrobe_items[:2] if w.get("id") is not None]
        if not selected_ids and wardrobe_items and wardrobe_items[0].get("id") is not None:
            selected_ids = [wardrobe_items[0].get("id")]
    else:
        selected_ids = []

    return {
        "selected_ids": selected_ids,
        "advice": "Отличный выбор на каждый день!",
    }


def generate_outfit_advice(wardrobe_items: list[dict], occasion: str) -> dict:
    """
    Текстовый анализ гардероба для повода: выбор вещей и совет стилиста.
    Возвращает {"selected_ids": [int, ...], "advice": str}.
    При ошибке парсинга — фолбэк (первые верх+низ, стандартный совет).
    """
    if not _GEMINI_AVAILABLE or not _client or not genai_types:
        logger.warning("Gemini недоступен, используем фолбэк для generate_outfit_advice")
        return _fallback_outfit_advice(wardrobe_items or [])

    if not wardrobe_items:
        return _fallback_outfit_advice([])

    wardrobe_text = json.dumps(wardrobe_items, ensure_ascii=False, indent=2)
    user_prompt = (
        "Гардероб клиента (список вещей с id, category, description, color):\n\n"
        f"{wardrobe_text}\n\n"
        f"Повод: {occasion}\n\n"
        "Верни только один валидный JSON с ключами selected_ids и advice, без markdown и лишнего текста."
    )

    full_prompt = f"{SYSTEM_PROMPT_STYLIST}\n\n{user_prompt}"

    try:
        response = _client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[genai_types.Content(role="user", parts=[genai_types.Part(text=full_prompt)])],
        )
        if not response or not response.text:
            return _fallback_outfit_advice(wardrobe_items)
        text = response.text.strip()
        data = _parse_json_from_response(text)
        if not data or not isinstance(data, dict):
            return _fallback_outfit_advice(wardrobe_items)

        selected_ids = data.get("selected_ids")
        advice = data.get("advice")
        if selected_ids is None:
            selected_ids = []
        if not isinstance(selected_ids, list):
            selected_ids = [x for x in [selected_ids] if x is not None]
        if not isinstance(advice, str):
            advice = "Отличный выбор на каждый день!"

        return {"selected_ids": selected_ids, "advice": (advice or "").strip() or "Отличный выбор на каждый день!"}
    except Exception as e:
        logger.warning("Ошибка generate_outfit_advice: %s", e)
        return _fallback_outfit_advice(wardrobe_items)


if __name__ == "__main__":
    # Тест: совет по гардеробу для повода
    fake_wardrobe = [
        {"id": 1, "category": "upper_body", "description": "long sleeve black turtleneck", "color": "black"},
        {"id": 2, "category": "upper_body", "description": "white cotton t-shirt, relaxed fit", "color": "white"},
        {"id": 3, "category": "lower_body", "description": "dark blue high-waist jeans", "color": "blue"},
        {"id": 4, "category": "lower_body", "description": "midi pencil skirt, grey", "color": "grey"},
    ]
    occasion = "В офис на важную встречу"
    result = generate_outfit_advice(fake_wardrobe, occasion)
    print("generate_outfit_advice result:", result)
