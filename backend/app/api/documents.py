from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Article, Source
from app.models.article import ArticleStatus
from app.schemas.document import DocumentImportOut, DocumentTextCreate
from app.services.document_parser import file_external_id, parse_upload
router = APIRouter(prefix="/documents", tags=["documents"])


async def _get_or_create_manual_source(session: AsyncSession) -> Source:
    result = await session.execute(select(Source).where(Source.type == "manual").limit(1))
    source = result.scalar_one_or_none()
    if source is not None:
        return source
    source = Source(name="Ручной импорт", url=None, type="manual", enabled=True, config={})
    session.add(source)
    await session.flush()
    return source

ALLOWED_EXTENSIONS = {".txt", ".md", ".markdown", ".pdf", ".docx", ".doc"}


@router.post("/import", response_model=DocumentImportOut, status_code=201)
async def import_document(
    file: UploadFile = File(...),
    title: str | None = Form(None),
    content_type: str = Form("document"),
    source_id: int | None = Form(None),
    session: AsyncSession = Depends(get_session),
) -> DocumentImportOut:
    filename = file.filename or "upload.txt"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported file type. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="Empty file")

    try:
        guessed_title, clean_text = parse_upload(filename, data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not parse file: {e}") from e

    if not clean_text.strip():
        raise HTTPException(status_code=422, detail="No text extracted from file")

    if source_id is not None:
        source = await session.get(Source, source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="Source not found")
        if source.type != "manual":
            raise HTTPException(status_code=422, detail="source_id must reference a manual source")
    else:
        source = await _get_or_create_manual_source(session)

    external_id = file_external_id(data)
    final_title = (title or guessed_title).strip() or guessed_title
    now = datetime.now(timezone.utc)
    synthetic_url = f"file://uploads/{external_id[:16]}"

    existing = await session.execute(
        select(Article).where(
            Article.source_id == source.id,
            Article.external_id == external_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="This file was already imported")

    article = Article(
        source_id=source.id,
        external_id=external_id,
        url=synthetic_url,
        title=final_title,
        content_clean=clean_text,
        content_type=content_type,
        ingest_kind="upload",
        fetched_at=now,
        status=ArticleStatus.EXTRACTED,
    )
    session.add(article)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Duplicate document") from None
    await session.refresh(article)

    from app.workers.tasks.filter import filter_article

    filter_article.delay(article.id)

    return DocumentImportOut(
        article_id=article.id,
        source_id=source.id,
        external_id=external_id,
        status=article.status,
    )


@router.post("", response_model=DocumentImportOut, status_code=201)
async def create_document_text(
    payload: DocumentTextCreate,
    session: AsyncSession = Depends(get_session),
) -> DocumentImportOut:
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="text is required")

    if payload.source_id is not None:
        source = await session.get(Source, payload.source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="Source not found")
        if source.type != "manual":
            raise HTTPException(status_code=422, detail="source_id must reference a manual source")
    else:
        source = await _get_or_create_manual_source(session)

    external_id = file_external_id(text.encode("utf-8"))
    now = datetime.now(timezone.utc)

    article = Article(
        source_id=source.id,
        external_id=external_id,
        url=f"file://paste/{external_id[:16]}",
        title=payload.title.strip(),
        content_clean=text,
        content_type=payload.content_type,
        ingest_kind="upload",
        fetched_at=now,
        status=ArticleStatus.EXTRACTED,
    )
    session.add(article)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Duplicate document") from None
    await session.refresh(article)

    from app.workers.tasks.filter import filter_article

    filter_article.delay(article.id)

    return DocumentImportOut(
        article_id=article.id,
        source_id=source.id,
        external_id=external_id,
        status=article.status,
    )
