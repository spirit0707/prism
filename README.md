# Prism

Платформа автоматического сбора, фильтрации и LLM-разметки открытых источников.

Источники: RSS, web-страницы, HTTP API и ручной импорт документов. Конвейер: источник → очищенный текст → фильтр по языку и ключевым словам → дедупликация → классификация по рубрикам + NER → ручное ревью (HITL) → экспорт датасетов (JSONL/CSV).

## Quick start

Требуется: Docker, Docker Compose, Ollama (на хосте).

```bash
# 1. Скопировать env и проверить порты
cp .env.example .env

# 2. На хосте: скачать модель и запустить Ollama
ollama pull qwen2.5:7b-instruct-q4_K_M
ollama serve  # если не запущен как сервис

# 3. Поднять инфраструктуру
docker compose up -d postgres redis

# 4. Поднять приложение
docker compose up backend worker worker-llm beat frontend
```

При первом старте сервис `migrate` прогоняет миграции Alembic и засевает рубрики.

После старта:
- Frontend: http://localhost:5173
- Backend API docs: http://localhost:8000/docs

## Стек

- **Backend**: Python 3.12 + FastAPI + Celery + SQLAlchemy (async) + Alembic
- **Frontend**: React 18 + Vite + TypeScript + shadcn/ui + Tailwind + TanStack Query
- **Data**: PostgreSQL 16 + pgvector, Redis
- **LLM**: Ollama (на хосте) + `qwen2.5:7b-instruct-q4_K_M`
- **Эмбеддинги**: `intfloat/multilingual-e5-small` (дедуп и семантический поиск)
- **Парсинг**: `feedparser` (RSS) + `trafilatura` (полный текст), `lingua` (язык)

## Pipeline

```
fetch → extract_content → detect_language → filter_keywords
     → embedding → dedupe → classify (LLM) → NER (LLM) → labeled
```

Каждая стадия — отдельная идемпотентная Celery-задача. Жизненный цикл статьи отражён в `articles.status`. Celery Beat запускает периодический сбор. Разметка идёт в отдельную очередь `llm` (сервис `worker-llm`).

## Архитектура

```
React (Vite) ──► FastAPI ──► PostgreSQL + pgvector
                    │            ▲
                    └── Redis ───┤
                        (broker) │
                    Celery workers + Beat
                                 │ HTTP
                                 ▼
                    Ollama (host) — qwen2.5:7b-instruct-q4_K_M
```

Новый источник подключается через `SourceAdapter` в `backend/app/services/sources/` (реализованы RSS, web, API; ручной импорт — отдельным потоком). Диаграммы и материалы — в `docs/`.

## Модель данных

- `sources` — источники (URL, тип, enabled, состояние сбора).
- `rubrics` — таксономия рубрик (CRUD из UI).
- `keyword_lists` — стоп-слова и required-слова.
- `articles` — статьи со статусом, `text_hash`, `embedding`.
- `article_rubrics` — мультиметки классификации + поля HITL.
- `entities` — результат NER с оффсетами и источником (`llm`/`human`).
- `prompts` — версионированные промпты (правятся из UI).
- `pipeline_events` — лог стадий для наблюдаемости.

## Интерфейс

Страницы: Dashboard, Articles, Article detail, Review (HITL), Sources, Taxonomy, Prompts, Import, Export, Search, Assistant, Settings.

## Разработка

- **Миграции**: `docker compose exec backend alembic revision --autogenerate -m "..."`; применённые файлы не редактировать.
- **Промпты**: правятся из UI (`/prompts`); сиды — только для первой установки.
- **Новая стадия пайплайна** → новый статус в enum `articles.status` + миграция.
- **shadcn-компоненты**: `cd frontend && npx shadcn@latest add <name>`.
- **LLM-ответы**: только через JSON Schema и `format: "json"`.
- **API-клиент фронта** генерируется из OpenAPI, не пишется руками.

## Тестирование

- Backend: `pytest` (API через `httpx.AsyncClient`, таски через `pytest-celery`, Ollama и RSS замоканы).
- Frontend: `vitest` + React Testing Library.
- E2E smoke: скрипты в `scripts/`.
