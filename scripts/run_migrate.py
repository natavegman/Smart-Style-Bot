"""
Применить миграции Alembic (использует migrations/). Запуск из корня проекта:
  python scripts/run_migrate.py
  python scripts/run_migrate.py downgrade -1
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if __name__ == "__main__":
    from alembic.config import Config
    from alembic import command

    alembic_cfg = Config(os.path.join(os.path.dirname(os.path.dirname(__file__)), "alembic.ini"))
    if len(sys.argv) > 1 and sys.argv[1] == "downgrade":
        command.downgrade(alembic_cfg, sys.argv[2] if len(sys.argv) > 2 else "-1")
    else:
        command.upgrade(alembic_cfg, "head")
