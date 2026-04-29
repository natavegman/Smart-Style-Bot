"""
Демо-скрипт: обработка вещей — удаление фона и обрезка.
Вызывает backend.app.core.garment_processing, не содержит бизнес-логики.

Примеры запуска (из корня проекта):

  # Один файл
  python scripts/run_garment_demo.py --input fixtures/test_images/sweater.png --output processed_wardrobe_v2/

  # Несколько файлов
  python scripts/run_garment_demo.py --input img1.png img2.jpg --output processed_wardrobe_v2/

  # Папка fixtures/test_images → processed_wardrobe_v2/
  python scripts/run_garment_demo.py --input fixtures/test_images --output processed_wardrobe_v2/
"""
import argparse
import os
import sys
from pathlib import Path

# Корень проекта
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.garment_processing import process_garment_as_is
from backend.app.core.logger import logger

DEFAULT_OUTPUT = "processed_wardrobe_v2"
SUPPORTED_EXT = (".png", ".jpg", ".jpeg", ".webp")


def collect_input_files(paths: list[Path]) -> list[Path]:
    """Собрать список файлов из путей (файлы или папки)."""
    result: list[Path] = []
    for p in paths:
        if not p.exists():
            logger.warning(f"Путь не найден: {p}")
            continue
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXT:
            result.append(p)
        elif p.is_dir():
            for f in sorted(p.iterdir()):
                if f.is_file() and f.suffix.lower() in SUPPORTED_EXT:
                    result.append(f)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Обработка фото одежды: удаление фона и обрезка (демо)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--input",
        "-i",
        nargs="+",
        default=["fixtures/test_images"],
        help="Входной файл(ы) или папка. По умолчанию: fixtures/test_images",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=PROJECT_ROOT / DEFAULT_OUTPUT,
        help=f"Папка для результатов. По умолчанию: {DEFAULT_OUTPUT}",
    )
    parser.add_argument(
        "--padding",
        "-p",
        type=int,
        default=10,
        help="Отступ в пикселях вокруг объекта (0 = без отступов)",
    )
    args = parser.parse_args()

    input_paths = [Path(p).resolve() if not Path(p).is_absolute() else Path(p) for p in args.input]
    output_dir = args.output if args.output.is_absolute() else PROJECT_ROOT / args.output
    output_dir.mkdir(parents=True, exist_ok=True)

    files = collect_input_files(input_paths)
    if not files:
        logger.warning("Нет файлов для обработки. Добавьте фото в fixtures/test_images/ или укажите --input.")
        return

    success = 0
    for f in files:
        out_name = f"{f.stem}_clean.png"
        out_path = output_dir / out_name
        if process_garment_as_is(f, out_path, padding=args.padding):
            success += 1

    logger.info(f"🎉 Обработано {success}/{len(files)} файлов. Результат в {output_dir}")


if __name__ == "__main__":
    logger.info("🚀 Запуск демо-скрипта обработки...")
    main()
    logger.info("🏁 Скрипт завершил работу.")
