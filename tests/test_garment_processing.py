"""
Тесты обработки фото одежды (garment_processing).
Используем mock rembg, чтобы не зависеть от поведения модели на синтетических данных.
"""
import io
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from backend.app.core.garment_processing import process_garment_as_is, process_garment_from_bytes


def _make_test_image(path: Path, size: tuple = (100, 100)) -> None:
    """Создать простой тестовый PNG (красный квадрат)."""
    img = Image.new("RGB", size, (255, 255, 255))
    x1, y1 = size[0] // 4, size[1] // 4
    x2, y2 = 3 * size[0] // 4, 3 * size[1] // 4
    for x in range(x1, x2):
        for y in range(y1, y2):
            img.putpixel((x, y), (255, 0, 0))
    img.save(path, format="PNG")


def _make_png_bytes_from_image(img: Image.Image) -> bytes:
    """Создать PNG-байты из PIL Image (как возвращает rembg)."""
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def temp_input_image(tmp_path: Path) -> Path:
    """Временное входное изображение."""
    p = tmp_path / "test_garment.png"
    _make_test_image(p)
    return p


@patch("backend.app.core.garment_processing.remove")
def test_process_garment_as_is_success(mock_remove, temp_input_image: Path, tmp_path: Path) -> None:
    """Обработка вещи: файл существует → успех."""
    with open(temp_input_image, "rb") as f:
        raw = f.read()
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    mock_remove.return_value = _make_png_bytes_from_image(img)

    output = tmp_path / "result.png"
    result = process_garment_as_is(temp_input_image, output, padding=5)
    assert result is True
    assert output.exists()
    out_img = Image.open(output)
    assert out_img.format == "PNG"
    assert out_img.mode in ("RGBA", "RGB")


def test_process_garment_as_is_file_not_found(tmp_path: Path) -> None:
    """Обработка: файл не найден → FileNotFoundError."""
    with pytest.raises(FileNotFoundError, match="не найден"):
        process_garment_as_is(tmp_path / "nonexistent.png", tmp_path / "out.png")


@patch("backend.app.core.garment_processing.remove")
def test_process_garment_from_bytes_success(mock_remove, tmp_path: Path) -> None:
    """Обработка из байтов: успех."""
    input_path = tmp_path / "input.png"
    _make_test_image(input_path)
    with open(input_path, "rb") as f:
        data = f.read()
    img = Image.open(io.BytesIO(data)).convert("RGBA")
    mock_remove.return_value = _make_png_bytes_from_image(img)

    output = tmp_path / "result_from_bytes.png"
    result = process_garment_from_bytes(data, output, padding=0)
    assert result is True
    assert output.exists()
