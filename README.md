# Prism

Локальная система автоматического сбора, фильтрации и LLM-разметки открытых источников.

MVP: RSS → классификация по рубрикам + NER → HITL-ревью → экспорт датасетов (JSONL/CSV).
Подробная архитектура и правила разработки — в [CLAUDE.md](CLAUDE.md).

## Quick start

Требуется: Docker, Docker Compose, Ollama (на хосте).

```bash
# 1. Скопировать env и проверить порты
cp .env.example .env

# 2. На хосте: скачать модель и запустить Ollama
ollama pull qwen3.5:9b
ollama serve  # если не запущен как сервис

# 3. Поднять инфраструктуру
docker compose up -d postgres redis

# 4. Поднять приложение
docker compose up backend worker beat frontend
```

После старта:
- Frontend: http://localhost:5173
- Backend API docs: http://localhost:8000/docs

## Стек

- **Backend**: Python 3.12 + FastAPI + Celery + SQLAlchemy (async) + Alembic
- **Frontend**: React 18 + Vite + TypeScript + shadcn/ui + Tailwind
- **Data**: PostgreSQL 16 + pgvector, Redis
- **LLM**: Ollama (host) + `qwen3.5:9b` (Q4_K_M)

## Pipeline

```
RSS → fetch → extract_content → language/keyword filter
    → embedding → dedupe → classify (LLM) → NER (LLM) → labeled
```

Каждая стадия — отдельная Celery-задача. Статусы фиксируются в `articles.status`.

## Разработка

См. [CLAUDE.md](CLAUDE.md) — правила работы с миграциями, промптами, shadcn-компонентами и тестированием.
