from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "010_universal_sources"
down_revision: str | None = "009_collector_config"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "sources",
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.alter_column("sources", "url", existing_type=sa.String(2048), nullable=True)
    op.drop_constraint("sources_url_key", "sources", type_="unique")
    op.create_index(
        "ix_sources_type_url_unique",
        "sources",
        ["type", "url"],
        unique=True,
        postgresql_where=sa.text("url IS NOT NULL"),
    )

    op.add_column(
        "articles",
        sa.Column("external_id", sa.String(512), nullable=True),
    )
    op.add_column(
        "articles",
        sa.Column("content_type", sa.String(32), nullable=False, server_default="document"),
    )
    op.add_column(
        "articles",
        sa.Column("ingest_kind", sa.String(32), nullable=False, server_default="rss"),
    )

    op.execute(
        sa.text(
            """
            UPDATE articles
            SET external_id = COALESCE(
                NULLIF(guid, ''),
                'url:' || url
            )
            WHERE external_id IS NULL
            """
        )
    )
    op.alter_column("articles", "external_id", nullable=False)

    op.alter_column("articles", "url", existing_type=sa.String(2048), nullable=True)
    op.drop_constraint("articles_url_key", "articles", type_="unique")
    op.create_index(
        "ix_articles_source_external_id",
        "articles",
        ["source_id", "external_id"],
        unique=True,
    )

    op.execute(
        sa.text(
            """
            INSERT INTO sources (name, url, type, enabled, config)
            SELECT 'Ручной импорт', NULL, 'manual', true, '{}'::jsonb
            WHERE NOT EXISTS (SELECT 1 FROM sources WHERE type = 'manual')
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_articles_source_external_id", table_name="articles")
    op.create_unique_constraint("articles_url_key", "articles", ["url"])
    op.alter_column("articles", "url", existing_type=sa.String(2048), nullable=False)
    op.drop_column("articles", "ingest_kind")
    op.drop_column("articles", "content_type")
    op.drop_column("articles", "external_id")

    op.drop_index("ix_sources_type_url_unique", table_name="sources")
    op.create_unique_constraint("sources_url_key", "sources", ["url"])
    op.alter_column("sources", "url", existing_type=sa.String(2048), nullable=False)
    op.drop_column("sources", "config")
