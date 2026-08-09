from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "002_filtering_dedup"
down_revision: str | None = "001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("articles", sa.Column("text_hash", sa.String(64)))
    op.add_column("articles", sa.Column("embedding", Vector(384)))
    op.create_index("ix_articles_text_hash", "articles", ["text_hash"])
    op.execute(
        "CREATE INDEX ix_articles_embedding "
        "ON articles USING hnsw (embedding vector_cosine_ops)"
    )

    op.create_table(
        "keyword_lists",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("words", sa.ARRAY(sa.String()), nullable=False, server_default="{}"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("keyword_lists")
    op.drop_index("ix_articles_embedding", table_name="articles")
    op.drop_index("ix_articles_text_hash", table_name="articles")
    op.drop_column("articles", "embedding")
    op.drop_column("articles", "text_hash")
