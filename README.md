# Smart Style Bot — AI-стилист с Virtual Try-On

Чат-бот: «шкаф в телефоне» + подбор образов из имеющейся одежды + советы по поводу + рекомендации что докупить (с примерами с российских маркетплейсов) + **примерка на фото (VTO)**.

## План

Подробный пошаговый план: [PLAN_РАЗРАБОТКИ.md](PLAN_РАЗРАБОТКИ.md).

## Окружение

- **Python:** 3.9+ (рекомендуется 3.11+)
- **PostgreSQL** — для БД (Docker или локально)
- **Fal.ai** — Virtual Try-On (модель Fashn)
- **Google Gemini** — анализ вещей (Vision), подбор луков (API или Vertex AI)

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env       # и при необходимости отредактируй .env
```

### Переменные окружения (.env)

| Переменная | Описание |
|------------|----------|
| `BOT_TOKEN` | Токен Telegram-бота (@BotFather) — **обязателен для запуска бота** |
| `DATABASE_URL` | PostgreSQL (async): `postgresql+asyncpg://user:pass@host:5432/dbname` |
| `STORAGE_PATH` | Корень хранилища файлов (по умолчанию `storage`) |
| `FAL_KEY` | API-ключ Fal.ai для VTO |
| `GEMINI_API_KEY` | Ключ Google Gemini (если не используешь Vertex AI) |
| `GEMINI_USE_VERTEX_AI` | `true` — использовать Vertex AI (обход geo-ограничений) |
| `GEMINI_PROJECT_ID`, `GEMINI_LOCATION` | Для Vertex AI |

### Vertex AI (Gemini, обход geo-ограничений)

Для Vertex AI нужен Google Cloud SDK. Если установлен в `~/google-cloud-sdk`:

```bash
export PATH="$HOME/google-cloud-sdk/bin:$PATH"
gcloud auth application-default login
```

В `.env` укажи:

```
GEMINI_USE_VERTEX_AI=true
GEMINI_PROJECT_ID=твой-gcp-project-id
GEMINI_LOCATION=us-central1
```

### Virtual Try-On (Fal.ai, Fashn)

Для примерки образов на фото пользователя нужен API-ключ Fal.ai:

```
FAL_KEY=твой-fal-api-key
```

Получить ключ: [fal.ai/dashboard](https://fal.ai/dashboard). Используется модель **Fashn** (`fal-ai/fashn/tryon/v1.6`). Для автоматического определения категории вещи (верх/низ/платье) используется Gemini Vision — нужен `GEMINI_API_KEY` или Vertex AI.

## Запуск бота

Из корня проекта:

```bash
python run_bot.py
```

Должны быть заданы `BOT_TOKEN` и при использовании БД — `DATABASE_URL`.

## Быстрый тест: обработка вещей

1. Положи фото вещи в `fixtures/test_images/` (см. [fixtures/test_images/README.md](fixtures/test_images/README.md)).

2. Запусти (из корня проекта):

```bash
python scripts/run_garment_demo.py
# или один файл:
python scripts/run_garment_demo.py -i path/to/photo.png -o processed_wardrobe_v2/
```

Результаты появятся в `processed_wardrobe_v2/` (или в указанной папке).

## Быстрый тест: Virtual Try-On

Полный пайплайн: препроцессинг вещи → анализ категории (Gemini Vision) → примерка (Fal Fashn).

1. Положи в корень проекта фото человека в полный рост (`test_person.jpg`) и фото вещи (`test_garment.jpg`).
2. В `.env` задай `FAL_KEY` и для анализа вещи — Gemini (`GEMINI_API_KEY` или Vertex AI).
3. Из корня проекта:

```bash
python -m backend.app.core.vto_pipeline
```

Результат сохранится в `test_result_vto.jpg`; в консоль выведется анализ LLM (категория и описание вещи). **VTO в боте отключён** — сценарий доступен только через пайплайн для будущего тестирования.

## Быстрый тест: Lookbook (коллаж в стиле Pinterest)

Генерация вертикального коллажа из вещей (rembg + тени). Один файл — один слайд; несколько путей — вещи друг под другом.

1. Положи в корень проекта фото вещи (например `test_garment.jpg`).
2. Из корня проекта:

```bash
python -m backend.app.core.collage_maker
```

Результат: `test_lookbook.jpg` (холст 1080×1920, бежевый фон, тени).

## Тесты

```bash
pytest tests/ -v
```

## Этап 1: БД и хранилище (Async)

Стек: SQLAlchemy 2.0 (Async), Alembic, PostgreSQL (asyncpg).

1. Запусти PostgreSQL (Docker):

```bash
docker compose up -d postgres
```

2. В `.env` укажи (по умолчанию для docker-compose):

```
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/smartstyle_db
```

3. Примени миграции (из **корня проекта**):

```bash
python scripts/run_migrate.py
```

4. Проверь работу (async):

```bash
python scripts/demo_etap1.py
```

Скрипт создаст пользователя и вещь.

Если нужно инициализировать Alembic с нуля с async-шаблоном:

```bash
alembic init -t async migrations
```

## Структура проекта

- `backend/app/models/` — User, Garment (и др.)
- `backend/app/repositories/` — async CRUD для User, Garment
- `backend/app/core/` — config, db, garment_processing, storage, **collage_maker** (Lookbook), **vto_pipeline** (VTO через Fal Fashn — только пайплайн), **ai_client** (Gemini Vision)
- `bot/` — Telegram-бот (aiogram 3.x): `main.py`, `handlers/` (start, upload, wardrobe, profile, stylist), `states.py`, `keyboards.py`
- `migrations/` — Alembic (версии в `migrations/versions/`)
- `scripts/` — run_migrate.py, run_garment_demo.py, demo_etap1.py, seed_data, seed_occasions
- `fixtures/test_images/` — тестовые фото одежды
- `tests/` — pytest-тесты
- `run_bot.py` — точка входа для запуска бота
