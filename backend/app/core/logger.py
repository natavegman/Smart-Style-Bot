"""
Централизованный логгер Smart Style Bot.
Пишет в файл logs/app_log.txt и в stdout.
"""
import logging
import os
import sys

# Создаем папку logs в корне проекта, если её нет
LOG_DIR = "logs"
if not os.path.exists(LOG_DIR):
    os.makedirs(LOG_DIR)

# Настройка форматера
formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Настройка хендлеров (куда писать)
file_handler = logging.FileHandler(os.path.join(LOG_DIR, "app_log.txt"), mode="a", encoding="utf-8")
file_handler.setFormatter(formatter)

stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setFormatter(formatter)

# Настройка основного логгера
logger = logging.getLogger("SmartStyleBot")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)


def log(message):
    """Функция-обертка для удобства (опционально)."""
    logger.info(message)
