# Prism

Локальная система автоматического сбора, фильтрации и LLM-разметки открытых источников.
MVP: RSS-источники → русскоязычные статьи → классификация по рубрикам + извлечение сущностей (NER) → HITL-ревью → экспорт датасетов (JSONL/CSV).
Архитектура расширяемая: новые источники (Telegram, web-скрейпинг, API), новые задачи разметки (sentiment, суммаризация) и мульти-пользовательский режим добавляются без переписывания ядра.

## Стек

- **Backend**: Python 3.12, FastAPI, Celery, SQLAlchemy 2.x (async), Alembic
- **Frontend**: React 18, Vite, TypeScript, shadcn/ui, TailwindCSS, TanStack Query, React Router, Recharts
- **Data**: PostgreSQL 16 + pgvector, Redis
- **LLM**: Ollama (host, Metal GPU) + `qwen3.5:9b` (Q4_K_M, 6.6GB, 256K контекст)
- **Эмбеддинги**: `intfloat/multilingual-e5-small` (sentence-transformers) для дедупа и будущего семантического поиска
- **Парсинг**: `feedparser` (RSS) + `trafilatura` (извлечение полного текста)
- **Определение языка**: `lingua-language-detector`

## Сервисная архитектура

```
React (Vite) ──► FastAPI ──► Postgres + pgvector
                    │            ▲
                    └── Redis ───┤
                        (broker) │
                    Celery workers: fetch_rss, extract_content,
                    detect_lang, filter, embed, dedupe, classify, ner
                    Celery Beat: периодический сбор
                                 │ HTTP
                                 ▼
                    Ollama (host) — qwen3.5:9b
```

Pipeline (по стадиям, каждая — отдельная Celery-задача, идемпотентная):

```
fetch_rss → extract_content → detect_language → filter_keywords
         → compute_embedding → dedupe (url/hash/vector)
         → classify (LLM) → extract_entities (LLM) → status=labeled
```

## Запуск dev-окружения

1. `cp .env.example .env` — проверить порты и креды.
2. На хосте: `ollama pull qwen3.5:9b && ollama serve` (если не запущен).
3. `docker compose up -d postgres redis` — поднять инфраструктуру.
4. `docker compose up backend worker beat frontend` — поднять приложение.
5. Фронт: http://localhost:5173 · API: http://localhost:8000/docs

Первый запуск: Alembic автоматически прогоняет миграции и сеет стартовые рубрики + промпты (`classify:v1`, `ner:v1`).

## Структура репозитория

```
prism/
├── docker-compose.yml
├── .env.example
├── CLAUDE.md
├── README.md
├── backend/
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── alembic/versions/
│   └── app/
│       ├── main.py              # FastAPI entrypoint
│       ├── config.py            # pydantic-settings
│       ├── db.py                # async SQLAlchemy engine/session
│       ├── models/              # ORM-модели
│       ├── schemas/             # Pydantic DTO
│       ├── api/                 # роутеры: articles, sources, rubrics, prompts, entities, stats, export
│       ├── services/            # бизнес-логика
│       ├── workers/
│       │   ├── celery_app.py
│       │   ├── beat_schedule.py
│       │   └── tasks/           # fetch, extract, filter, dedupe, llm
│       ├── llm/
│       │   ├── ollama_client.py
│       │   ├── prompt_registry.py   # загрузка активных промптов из БД + кеш
│       │   └── seed_prompts/        # YAML-сиды (только для миграций)
│       └── utils/
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── components.json          # shadcn/ui config
│   └── src/
│       ├── lib/api.ts           # OpenAPI-клиент + TanStack Query hooks
│       ├── components/ui/       # shadcn примитивы (только через `shadcn add`)
│       ├── components/          # прикладные компоненты (ArticleTable, EntityHighlight, ...)
│       └── pages/               # Dashboard, Articles, ArticleDetail, Review, Sources, Taxonomy, Prompts, Export
└── docs/
    └── architecture.md          # детальная диаграмма + описание стадий
```

## Модель данных (ключевое)

- `sources` — RSS-источники (URL, enabled, last_fetched_at, etag).
- `rubrics` — таксономия (CRUD из UI, поддерживает enable/disable и сортировку).
- `keyword_lists` — стоп-слова и required-слова (CRUD из UI).
- `articles` — статьи со статусом жизненного цикла (`new|extracted|filtered|deduped|labeled|rejected_*|duplicate|failed`), `text_hash`, `embedding vector(384)`.
- `article_labels` — результат классификации + HITL-поля (`reviewed_by_human`, `reviewer_rubric_id`, `reviewed_at`). `prompt_version` ссылается на `prompts.id`.
- `entities` — NER со `source` (`llm|human`), оффсетами в тексте.
- `prompts` — версионированные промпты (key+version, system/user-template/json_schema, is_active).
- `pipeline_events` — лог стадий для observability.

## LLM-слой

- Ollama крутится на **хосте** (не в docker), backend обращается к `http://host.docker.internal:11434`.
- Одна резидентная модель `qwen3.5:9b` (`keep_alive=24h`).
- Все вызовы — через `format: "json"` + JSON Schema (никакого regex-парсинга ответов).
- Celery worker concurrency = 2 (чтобы не конфликтовать с IDE/браузером на 16GB).

### Управление промптами

**Промпты хранятся в БД и правятся из UI** на странице `/prompts`:
- Monaco-editor для system / user-template (Jinja2).
- Редактор JSON Schema с валидацией.
- **Test Run** — прогон черновика на существующей статье без записи в БД, с выводом latency и diff к активной версии.
- Версии неизменяемы, активация атомарна (partial-уникальный индекс `(key) WHERE is_active`).
- Откат — одной кнопкой на любую предыдущую версию.

Сиды `classify:v1` и `ner:v1` применяются только при первом запуске.

## HITL (human-in-the-loop)

- Страница `/review` — очередь с приоритетом: низкий `rubric_confidence`, свежие, не-reviewed.
- Клавиатурные шорткаты: `J/K` (след/пред), `1-9` (выбрать рубрику), `Enter` (approve), `R` (reject).
- Редактирование сущностей — drag-select по тексту статьи, INSERT/UPDATE в `entities` с `source='human'`.
- Флаг `reviewed_by_human=true` — критерий gold-dataset при экспорте.

## Правила работы с кодом

- **Миграции**: `docker compose exec backend alembic revision --autogenerate -m "..."`; никогда не править сгенерированные файлы после применения.
- **Промпты**: правятся только из UI (`/prompts`). Сиды в `backend/app/llm/seed_prompts/` — только для первой установки.
- **Новая стадия пайплайна** → новый статус в enum `articles.status` + миграция.
- **shadcn-компоненты**: `cd frontend && npx shadcn@latest add <name>`; не копировать вручную.
- **LLM-ответы**: всегда через JSON Schema + `format: "json"`. Любой fallback-парсинг запрещён.
- **API-клиент фронта**: генерируется из FastAPI OpenAPI (`openapi-typescript-codegen`), не пишется руками.

## Наблюдаемость (MVP)

- Логи backend/worker — stdout (просмотр через `docker compose logs -f backend worker`).
- Таблица `pipeline_events` фиксирует latency и ошибки по каждой стадии.
- Дашборд `/` показывает здоровье источников, распределение по рубрикам, состояние очередей.

## Тестирование

- **Backend**: `pytest` + `httpx.AsyncClient` (API), `pytest-celery` (таски). Ollama замокан через `respx`/`responses`. RSS — фейковый XML-файл в fixtures.
- **Frontend**: `vitest` + React Testing Library для критичных компонентов (EntityHighlight, RubricPicker).
- **E2E smoke**: `scripts/smoke.sh` — добавить источник, триггернуть сбор, дождаться labeled-статьи, проверить экспорт.

## За рамками MVP

- Sentiment и суммаризация (добавляются как новые Celery-задачи + колонки в `article_labels` + новые промпты в `/prompts`).
- Источники: Telegram, web-скрейпинг, прямые API (подключаются через интерфейс `SourceAdapter`).
- Семантический поиск по статьям (инфраструктура pgvector уже готова).
- Мульти-пользовательский режим + JWT auth + роли.
- Fine-tune локальной модели на gold-dataset (human-reviewed корпус).
- Алерты по ключевым сущностям (webhook/Telegram).
