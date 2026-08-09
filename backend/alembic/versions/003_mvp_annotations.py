from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "003_mvp_annotations"
down_revision: str | None = "002_filtering_dedup"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("articles", sa.Column("llm_rubric_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_articles_llm_rubric_id",
        "articles",
        "rubrics",
        ["llm_rubric_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("articles", sa.Column("llm_confidence", sa.Float(), nullable=True))
    op.add_column("articles", sa.Column("llm_entities", postgresql.JSONB(astext_type=sa.Text()), nullable=True))

    op.add_column("articles", sa.Column("human_rubric_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_articles_human_rubric_id",
        "articles",
        "rubrics",
        ["human_rubric_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("articles", sa.Column("human_entities", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column(
        "articles",
        sa.Column("reviewed_by_human", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("articles", "reviewed_by_human")
    op.drop_column("articles", "human_entities")
    op.drop_constraint("fk_articles_human_rubric_id", "articles", type_="foreignkey")
    op.drop_column("articles", "human_rubric_id")

    op.drop_column("articles", "llm_entities")
    op.drop_column("articles", "llm_confidence")
    op.drop_constraint("fk_articles_llm_rubric_id", "articles", type_="foreignkey")
    op.drop_column("articles", "llm_rubric_id")
