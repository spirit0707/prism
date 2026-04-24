"""Initial schema: sources, rubrics, articles, pipeline_events

Revision ID: 001_initial
Revises:
Create Date: 2026-04-24

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False, unique=True),
        sa.Column("type", sa.String(32), nullable=False, server_default="rss"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True)),
        sa.Column("etag", sa.String(512)),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "rubrics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("description", sa.Text()),
        sa.Column("color", sa.String(32)),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("rubrics.id", ondelete="SET NULL")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "articles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False, unique=True),
        sa.Column("guid", sa.String(512)),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("content_raw", sa.Text()),
        sa.Column("content_clean", sa.Text()),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("fetched_at", sa.DateTime(timezone=True)),
        sa.Column("language", sa.String(8)),
        sa.Column("status", sa.String(32), nullable=False, server_default="new"),
        sa.Column("error_message", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_articles_status_published", "articles", ["status", "published_at"])
    op.create_index("ix_articles_source_published", "articles", ["source_id", "published_at"])

    op.create_table(
        "pipeline_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("article_id", sa.Integer(), sa.ForeignKey("articles.id", ondelete="CASCADE")),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("sources.id", ondelete="CASCADE")),
        sa.Column("stage", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_pipeline_events_article", "pipeline_events", ["article_id"])
    op.create_index("ix_pipeline_events_created", "pipeline_events", ["created_at"])

    op.bulk_insert(
        sa.table(
            "rubrics",
            sa.column("name", sa.String),
            sa.column("color", sa.String),
            sa.column("sort_order", sa.Integer),
        ),
        [
            {"name": "Политика", "color": "#ef4444", "sort_order": 10},
            {"name": "Экономика", "color": "#f59e0b", "sort_order": 20},
            {"name": "IT и технологии", "color": "#3b82f6", "sort_order": 30},
            {"name": "Наука", "color": "#8b5cf6", "sort_order": 40},
            {"name": "Общество", "color": "#10b981", "sort_order": 50},
            {"name": "Культура", "color": "#ec4899", "sort_order": 60},
            {"name": "Спорт", "color": "#06b6d4", "sort_order": 70},
            {"name": "Происшествия", "color": "#64748b", "sort_order": 80},
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_pipeline_events_created", table_name="pipeline_events")
    op.drop_index("ix_pipeline_events_article", table_name="pipeline_events")
    op.drop_table("pipeline_events")
    op.drop_index("ix_articles_source_published", table_name="articles")
    op.drop_index("ix_articles_status_published", table_name="articles")
    op.drop_table("articles")
    op.drop_table("rubrics")
    op.drop_table("sources")
