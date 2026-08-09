from datetime import datetime

from sqlalchemy.dialects.postgresql import JSONB
from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

EMBEDDING_DIM = 384


class ArticleStatus:
    NEW = "new"
    EXTRACTED = "extracted"
    FILTERED = "filtered"
    DEDUPED = "deduped"
    LABELED = "labeled"
    REJECTED_LANG = "rejected_lang"
    REJECTED_FILTER = "rejected_filter"
    REJECTED_HUMAN = "rejected_human"
    DUPLICATE = "duplicate"
    FAILED = "failed"


class Article(Base, TimestampMixin):
    __tablename__ = "articles"
    __table_args__ = (
        Index("ix_articles_status_published", "status", "published_at"),
        Index("ix_articles_source_published", "source_id", "published_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(String(512), nullable=False)
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    guid: Mapped[str | None] = mapped_column(String(512))
    content_type: Mapped[str] = mapped_column(String(32), nullable=False, default="document")
    ingest_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="rss")
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content_raw: Mapped[str | None] = mapped_column(Text)
    content_clean: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    language: Mapped[str | None] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=ArticleStatus.NEW)
    error_message: Mapped[str | None] = mapped_column(Text)
    text_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))

    llm_rubric_id: Mapped[int | None] = mapped_column(ForeignKey("rubrics.id", ondelete="SET NULL"))
    llm_confidence: Mapped[float | None] = mapped_column(nullable=True)
    llm_entities: Mapped[dict | None] = mapped_column(JSONB)

    human_rubric_id: Mapped[int | None] = mapped_column(ForeignKey("rubrics.id", ondelete="SET NULL"))
    human_entities: Mapped[dict | None] = mapped_column(JSONB)
    reviewed_by_human: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
