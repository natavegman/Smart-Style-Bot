#!/usr/bin/env python3
"""
Запуск Telegram-бота.
Использование: python run_bot.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bot.main import main

if __name__ == "__main__":
    asyncio.run(main())
