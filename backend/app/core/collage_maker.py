"""
Генератор Lookbook-коллажей в стиле Pinterest.
rembg + Pillow: удаление фона, обрезка, вертикальный холст с тенями.
"""
import io
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageFilter


def _remove_bg_and_crop(image_path: str) -> Optional[Image.Image]:
    """
    Читает файл, прогоняет через rembg.remove, конвертирует в RGBA,
    обрезает пустые пиксели по bbox. Возвращает очищенное изображение или None.
    """
    try:
        from rembg import remove
    except ImportError:
        raise ImportError("rembg не установлен: pip install rembg")

    path = Path(image_path)
    if not path.exists():
        return None

    with open(path, "rb") as f:
        input_bytes = f.read()

    output_bytes = remove(input_bytes)
    img = Image.open(io.BytesIO(output_bytes)).convert("RGBA")

    bbox = img.getbbox()
    if bbox is None:
        return img
    return img.crop(bbox)


def _drop_shadow(
    img: Image.Image,
    offset: Tuple[int, int] = (10, 10),
    blur_radius: int = 12,
    shadow_color: Tuple[int, int, int, int] = (60, 60, 60, 140),
) -> Image.Image:
    """
    Создаёт слой с тенью по альфа-каналу img: смещение, размытие, цвет.
    Возвращает RGBA-изображение (расширенное под смещение и размытие).
    """
    w, h = img.size
    alpha = img.split()[3]
    shadow = Image.new("RGBA", img.size, shadow_color)
    shadow.putalpha(alpha)
    pad = blur_radius + max(abs(offset[0]), abs(offset[1]))
    expanded = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    expanded.paste(shadow, (pad + offset[0], pad + offset[1]))
    return expanded.filter(ImageFilter.GaussianBlur(radius=blur_radius))


def create_lookbook(garment_paths: List[str], output_path: str) -> str:
    """
    Создаёт вертикальный Lookbook-коллаж в стиле Pinterest.

    - Холст 1080x1920, базовый цвет #F5F5DC (бежевый) или #F0F0F0 (серый).
    - Каждое фото вещи: rembg + crop, масштаб по ширине, отступы между блоками.
    - Перед вставкой вещи рисуется лёгкая тень (drop shadow) для объёма.

    Args:
        garment_paths: список путей к фото вещей (например верх и низ).
        output_path: куда сохранить итоговый коллаж.

    Returns:
        output_path при успехе.
    """
    canvas_width = 1080
    canvas_height = 1920
    background_color = (0xF5, 0xF5, 0xDC)  # beige
    padding_top_bottom = 48
    padding_sides = 56
    gap_between = 32
    shadow_offset = (10, 10)
    shadow_blur = 12

    processed: List[Image.Image] = []
    for p in garment_paths:
        img = _remove_bg_and_crop(p)
        if img is None:
            continue
        processed.append(img)

    if not processed:
        raise ValueError("Ни одна вещь не удалась обработать")

    max_item_width = canvas_width - padding_sides * 2
    total_height = padding_top_bottom * 2
    scaled: List[Image.Image] = []
    for img in processed:
        w, h = img.size
        scale = min(1.0, max_item_width / w) if w > 0 else 1.0
        new_w = int(w * scale)
        new_h = int(h * scale)
        resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        scaled.append(resized)
        total_height += resized.height + gap_between
    total_height -= gap_between

    scale_canvas = 1.0
    if total_height > canvas_height:
        scale_canvas = (canvas_height - padding_top_bottom * 2) / (total_height - padding_top_bottom * 2)
        scaled = [
            s.resize((int(s.width * scale_canvas), int(s.height * scale_canvas)), Image.Resampling.LANCZOS)
            for s in scaled
        ]
        total_height = int(total_height * scale_canvas)

    canvas = Image.new("RGB", (canvas_width, canvas_height), background_color)
    y = padding_top_bottom

    pad = shadow_blur + max(abs(shadow_offset[0]), abs(shadow_offset[1]))
    for img in scaled:
        w, h = img.size
        x = (canvas_width - w) // 2
        shadow_layer = _drop_shadow(img, offset=shadow_offset, blur_radius=shadow_blur)
        sx = x - pad - shadow_offset[0]
        sy = y - pad - shadow_offset[1]
        canvas_rgba = canvas.convert("RGBA")
        canvas_rgba.paste(shadow_layer, (sx, sy), shadow_layer.split()[3])
        canvas_rgba.paste(img, (x, y), img.split()[3])
        canvas = canvas_rgba.convert("RGB")
        y += h + gap_between

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, format="PNG", optimize=True)
    return output_path


def create_2d_overlay(
    person_path: str,
    garment_path: str,
    category: str,
    output_path: str,
) -> str:
    """
    2D-наложение вещи на фото человека ("бумажная кукла").
    Эвристики масштаба и позиции по категории (верх/низ).
    """
    person_img = Image.open(person_path).convert("RGBA")
    garment_img = _remove_bg_and_crop(garment_path)
    if garment_img is None:
        return person_path

    cat = category.lower()
    pw, ph = person_img.size
    gw, gh = garment_img.size
    if gw <= 0 or gh <= 0:
        return person_path

    # Целевая ширина и позиция по категории (подогнано под фото с пустым фоном по краям)
    if "upper" in cat or "top" in cat:
        target_width = int(pw * 0.48)
        pos_x = (pw - target_width) // 2
        pos_y = int(ph * 0.19)
    elif "lower" in cat or "bottom" in cat:
        target_width = int(pw * 0.42)
        pos_x = (pw - target_width) // 2
        pos_y = int(ph * 0.50)
    else:
        target_width = int(pw * 0.40)
        pos_x = (pw - target_width) // 2
        pos_y = int(ph * 0.35)

    scale = target_width / gw
    new_gw = target_width
    new_gh = int(gh * scale)
    garment_resized = garment_img.resize((new_gw, new_gh), Image.Resampling.LANCZOS)

    person_img.paste(garment_resized, (pos_x, pos_y), garment_resized.split()[3])

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    person_img.convert("RGB").save(output_path, format="JPEG", quality=92)
    return output_path


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent.parent.parent
    test_garment = root / "test_garment.jpg"
    test_out = root / "test_lookbook.jpg"
    if not test_garment.exists():
        print("Положи test_garment.jpg в корень проекта.")
        exit(1)
    out = create_lookbook([str(test_garment)], str(test_out))
    print("Lookbook сохранён:", out)

    test_person = root / "test_person.jpg"
    test_2d_out = root / "test_2d_overlay.jpg"
    if test_person.exists():
        out_2d = create_2d_overlay(
            str(test_person),
            str(test_garment),
            "upper_body",
            str(test_2d_out),
        )
        print("2D Overlay сохранён:", out_2d)
