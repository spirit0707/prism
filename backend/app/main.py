from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import articles, rubrics, sources


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(
    title="Prism API",
    version="0.1.0",
    description="Автоматический сбор, фильтрация и LLM-разметка открытых источников",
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
app.include_router(articles.router, prefix="/api/v1")
app.include_router(rubrics.router, prefix="/api/v1")
