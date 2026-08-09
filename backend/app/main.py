import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    articles,
    assistant,
    documents,
    keyword_lists,
    prompts,
    rubrics,
    sources,
    system,
)
from app.config import settings
from app.services.embedder import get_model

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    prewarm_task: asyncio.Task[None] | None = None
    if settings.embedding_prewarm:

        async def _prewarm() -> None:
            try:
                await run_in_threadpool(get_model)
            except Exception as e:
                logger.warning("Embedding model prewarm failed (search will load on first use): %s", e)

        prewarm_task = asyncio.create_task(_prewarm())
    try:
        yield
    finally:
        if prewarm_task is not None and not prewarm_task.done():
            prewarm_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await prewarm_task


app = FastAPI(
    title="Prism API",
    version="0.1.0",
    description="Универсальная платформа сбора, фильтрации и LLM-разметки документов",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=False,
)


@app.get("/health", tags=["system"])
async def health() -> dict:
    return {"status": "ok"}


app.include_router(sources.router, prefix="/api/v1")
app.include_router(documents.router, prefix="/api/v1")
app.include_router(articles.router, prefix="/api/v1")
app.include_router(rubrics.router, prefix="/api/v1")
app.include_router(keyword_lists.router, prefix="/api/v1")
app.include_router(prompts.router, prefix="/api/v1")
app.include_router(system.router, prefix="/api/v1")
app.include_router(assistant.router, prefix="/api/v1")
