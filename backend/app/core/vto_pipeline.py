"""
Изолированный пайплайн Virtual Try-On (VTO) через Fal.ai Fashn VTON.
Шаг 1: препроцессинг вещи (квадратный холст без rembg). Шаг 2: вызов fal-ai/fashn/tryon/v1.6.
Стек: Pillow, fal-client. Для теста: python -m backend.app.core.vto_pipeline
"""
import io
import os
import sys
import tempfile
import asyncio
from pathlib import Path
from typing import Optional, Tuple

# Логирование
try:
    from backend.app.core.logger import logger
except ImportError:
    import logging
    logger = logging.getLogger("VTOPipeline")
    if not logger.handlers:
        logger.addHandler(logging.StreamHandler(sys.stdout))
        logger.setLevel(logging.INFO)

# Fal
_FAL_AVAILABLE = False
try:
    import fal_client
    _FAL_AVAILABLE = True
except ImportError:
    pass

# Таймаут VTO (Fashn tryon может работать 60–120 сек)
VTO_TIMEOUT = 120
FASHN_ENDPOINT = "fal-ai/fashn/tryon/v1.6"

# Маппинг категорий LLM (upper_body, lower_body, dresses) в категории Fashn (tops, bottoms, one-pieces)
_CATEGORY_TO_FASHN = {
    "upper_body": "tops",
    "lower_body": "bottoms",
    "dresses": "one-pieces",
}


def _load_image_bytes(path: str) -> Optional[bytes]:
    """Загружает файл в байты. Поддержка пути или URL не реализована (только локальный путь)."""
    path = Path(path)
    if not path.exists():
        logger.warning("Файл не найден: %s", path)
        return None
    try:
        with open(path, "rb") as f:
            return f.read()
    except Exception as e:
        logger.error("Ошибка чтения %s: %s", path, e)
        return None


def preprocess_garment(garment_path: str, output_path: Optional[str] = None, padding: int = 0) -> Optional[str]:
    """
    Препроцессинг без rembg: просто центрируем сырое фото на белом квадратном холсте,
    чтобы Fashn не сплющивал широкие фотографии.
    """
    try:
        from PIL import Image

        path = Path(garment_path)
        if not path.exists():
            logger.error("Файл не найден: %s", garment_path)
            return None

        img = Image.open(path).convert("RGB")

        # Создаем белый квадратный холст по большей стороне
        max_dim = max(img.width, img.height)
        canvas_size = max_dim + padding * 2
        final_img = Image.new("RGB", (canvas_size, canvas_size), (255, 255, 255))

        # Вставляем оригинальное фото в центр
        offset_x = (canvas_size - img.width) // 2
        offset_y = (canvas_size - img.height) // 2
        final_img.paste(img, (offset_x, offset_y))

        if output_path is None:
            fd = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
            output_path = fd.name
            fd.close()
        else:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        final_img.save(output_path, format="JPEG")
        logger.info("Квадратное фото сохранено: %s", output_path)
        return output_path

    except Exception as e:
        logger.error("Ошибка обработки изображения: %s", e)
        return None


def _category_to_description(category: Optional[str]) -> str:
    """Маппинг категории гардероба в текстовое описание для idm-vton."""
    if not category:
        return "Casual top and bottom"
    c = (category or "").strip().lower()
    if c in ("top", "shirt", "t-shirt", "sweater", "hoodie", "blouse", "jacket", "outerwear"):
        return "Short Sleeve Round Neck T-shirts"
    if c in ("bottom", "jeans", "pants", "trousers", "shorts"):
        return "Long pants"
    if c == "skirt":
        return "Skirt"
    if c in ("dress", "one-pieces"):
        return "Dress"
    return "Casual garment"


def run_vto_sync(
    human_image_path: str,
    garment_image_path: str,
    category: str,
    description: str,
    fal_key: Optional[str] = None,
    timeout: int = VTO_TIMEOUT,
) -> Optional[str]:
    """
    Синхронный вызов fal-ai/fashn/tryon/v1.6. Загружает файлы, вызывает API, возвращает URL результата.
    description в сигнатуре сохранён для совместимости; Fashn в аргументы API не принимает.

    Args:
        human_image_path: путь к фото человека (полный рост/по пояс).
        garment_image_path: путь к фото вещи (обычно результат preprocess_garment: без фона, на квадратном холсте).
        category: категория вещи — upper_body, lower_body или dresses (маппится в tops/bottoms/one-pieces).
        description: описание вещи (не передаётся в Fashn, только для совместимости).
        fal_key: API-ключ Fal. Если None — берётся из os.environ["FAL_KEY"].
        timeout: таймаут запроса в секундах (рекомендуется не менее 120).

    Returns:
        URL итогового изображения или None.
    """
    if not _FAL_AVAILABLE:
        logger.error("fal_client не установлен. pip install fal-client")
        return None

    human_path = Path(human_image_path)
    garment_path = Path(garment_image_path)
    if not human_path.exists():
        logger.error("Фото человека не найдено: %s", human_image_path)
        return None
    if not garment_path.exists():
        logger.error("Фото вещи не найдено: %s", garment_image_path)
        return None

    key = fal_key or os.environ.get("FAL_KEY")
    if not key:
        logger.error("FAL_KEY не задан.")
        return None

    # Маппинг категорий LLM -> Fashn (tops, bottoms, one-pieces)
    cat_clean = (category or "upper_body").strip().lower()
    if cat_clean not in _CATEGORY_TO_FASHN:
        cat_clean = "upper_body"
    mapped_category = _CATEGORY_TO_FASHN[cat_clean]

    os.environ.setdefault("FAL_KEY", key)
    logger.info("Отправка в Fal.ai (Fashn tryon v1.6)...")
    timeout = max(timeout, 120)
    try:
        client = fal_client.SyncClient(key=key, default_timeout=timeout)
        try:
            human_url = fal_client.encode_file(str(human_path))
            garment_url = fal_client.encode_file(str(garment_path))
        except Exception:
            human_url = client.upload_file(str(human_path))
            garment_url = client.upload_file(str(garment_path))

        logger.info("Ожидание ответа (до %s сек)...", timeout)
        result = client.run(
            FASHN_ENDPOINT,
            arguments={
                "model_image": human_url,
                "garment_image": garment_url,
                "category": mapped_category,
                "garment_photo_type": "auto",
            },
            timeout=timeout,
        )
    except Exception as e:
        logger.exception("Ошибка Fal.ai Fashn tryon: %s", e)
        return None

    if not result:
        logger.warning("Пустой ответ от Fal.")
        return None
    # Fashn v1.6 возвращает { "images": [ { "url": "..." } ] }
    images = result.get("images") if isinstance(result, dict) else None
    if images and len(images) > 0 and isinstance(images[0], dict) and images[0].get("url"):
        logger.info("VTO успешно, URL получен.")
        return images[0]["url"]
    logger.warning("Неожиданный формат ответа: %s", result)
    return None


async def run_vto(
    human_image_path: str,
    garment_image_path: str,
    category: str,
    description: str,
    fal_key: Optional[str] = None,
    timeout: int = VTO_TIMEOUT,
) -> Optional[str]:
    """Асинхронная обёртка над run_vto_sync."""
    return await asyncio.to_thread(
        run_vto_sync,
        human_image_path,
        garment_image_path,
        category,
        description,
        fal_key,
        timeout,
    )


def run_full_pipeline(
    human_image_path: str,
    garment_image_path: str,
    fal_key: Optional[str] = None,
    save_result_path: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str], dict]:
    """
    Полный пайплайн: препроцессинг (rembg + trim + квадратный холст) → анализ LLM → VTO.

    В Fal.ai передаётся processed_garment (фон удалён, вещь на квадратном прозрачном холсте без искажения пропорций).

    Returns:
        (path_or_url_result, path_processed_garment, analysis_dict).
        path_processed_garment — временный файл после preprocess (для LLM), можно удалить.
    """
    from backend.app.core.ai_client import analyze_garment_vision

    fallback_analysis = {"category": "upper_body", "description": "casual garment"}
    logger.info("=== Старт VTO пайплайна ===")
    processed_garment = preprocess_garment(garment_image_path, output_path=None, padding=10)
    if not processed_garment:
        return None, None, fallback_analysis

    logger.info("Анализ вещи (Gemini Vision, по очищенному фото)...")
    try:
        analysis = analyze_garment_vision(processed_garment)
        if not analysis or not isinstance(analysis, dict):
            analysis = fallback_analysis
        category = (analysis.get("category") or "upper_body").strip().lower()
        if category not in ("upper_body", "lower_body", "dresses"):
            category = "upper_body"
        description = (analysis.get("description") or "casual garment").strip()[:200]
        analysis = {"category": category, "description": description}
    except Exception as e:
        logger.warning("Ошибка анализа вещи LLM, фолбэк: %s", e)
        analysis = fallback_analysis
        category = analysis["category"]
        description = analysis["description"]

    logger.info("Анализ LLM: %s", analysis)
    logger.info("VTO: в Fal уходит обработанное фото вещи (без фона, квадратный холст).")
    url = run_vto_sync(
        human_image_path,
        processed_garment,
        category=category,
        description=description,
        fal_key=fal_key,
        timeout=VTO_TIMEOUT,
    )
    if not url:
        if processed_garment and processed_garment.startswith(tempfile.gettempdir()):
            try:
                os.remove(processed_garment)
            except OSError:
                pass
        return None, processed_garment, analysis

    if save_result_path:
        logger.info("Скачивание результата в %s...", save_result_path)
        try:
            import urllib.request
            urllib.request.urlretrieve(url, save_result_path)
            logger.info("Результат сохранён: %s", save_result_path)
            return save_result_path, processed_garment, analysis
        except Exception as e:
            logger.error("Ошибка сохранения результата: %s", e)
    return url, processed_garment, analysis


if __name__ == "__main__":
    # Локальный тест: test_person.jpg, test_garment.jpg -> test_result_vto.jpg через run_full_pipeline
    import os as _os
    _root = Path(__file__).resolve().parent.parent.parent.parent
    try:
        from dotenv import load_dotenv
        load_dotenv(_root / ".env")
    except ImportError:
        pass
    _person = _root / "test_person.jpg"
    _garment = _root / "test_garment.jpg"
    _out = _root / "test_result_vto.jpg"

    for _p in (_person, _garment):
        if not _p.exists():
            print("Файл не найден: %s. Создайте test_person.jpg и test_garment.jpg в корне проекта." % _p)
            sys.exit(1)

    key = _os.environ.get("FAL_KEY")
    if not key:
        print("Задайте FAL_KEY в .env или export FAL_KEY=...")
        sys.exit(1)

    print("Запуск полного пайплайна (preprocess -> LLM -> Fal.ai)...")
    result_path, processed_path, result_dict = run_full_pipeline(
        str(_person),
        str(_garment),
        fal_key=key,
        save_result_path=str(_out),
    )
    print("Анализ LLM:", result_dict)

    if not result_path:
        print("VTO не вернул результат.")
        if processed_path and processed_path.startswith(tempfile.gettempdir()):
            try:
                _os.remove(processed_path)
            except OSError:
                pass
        sys.exit(1)
    print("Готово: %s" % result_path)
    if processed_path and processed_path.startswith(tempfile.gettempdir()):
        try:
            _os.remove(processed_path)
        except OSError:
            pass
