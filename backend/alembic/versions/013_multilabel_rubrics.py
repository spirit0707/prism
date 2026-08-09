from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "013_multilabel_rubrics"
down_revision: str | None = "012_revert_ner_eight_types"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "article_rubrics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "article_id",
            sa.Integer(),
            sa.ForeignKey("articles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "rubric_id",
            sa.Integer(),
            sa.ForeignKey("rubrics.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "article_id", "rubric_id", "source", name="uq_article_rubric_source"
        ),
    )
    op.create_index(
        "ix_article_rubrics_article", "article_rubrics", ["article_id"]
    )
    op.create_index(
        "ix_article_rubrics_rubric_source",
        "article_rubrics",
        ["rubric_id", "source"],
    )

    op.add_column("rubrics", sa.Column("embedding", Vector(384), nullable=True))
    op.add_column(
        "rubrics",
        sa.Column("embedding_text_hash", sa.String(64), nullable=True),
    )
    op.execute(
        "CREATE INDEX ix_rubrics_embedding "
        "ON rubrics USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_rubrics_embedding")
    op.drop_column("rubrics", "embedding_text_hash")
    op.drop_column("rubrics", "embedding")

    op.drop_index("ix_article_rubrics_rubric_source", table_name="article_rubrics")
    op.drop_index("ix_article_rubrics_article", table_name="article_rubrics")
    op.drop_table("article_rubrics")
