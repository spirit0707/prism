from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "006_prompt_versions"
down_revision: str | None = "005_prompt_templates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("prompt_templates", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.execute("UPDATE prompt_templates SET version = 1 WHERE version IS NULL")
    op.alter_column("prompt_templates", "version", server_default=None)

    op.execute("ALTER TABLE prompt_templates DROP CONSTRAINT IF EXISTS prompt_templates_key_key")
    op.create_unique_constraint(
        "uq_prompt_templates_key_version", "prompt_templates", ["key", "version"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_prompt_templates_key_version", "prompt_templates", type_="unique")
    op.create_unique_constraint("prompt_templates_key_key", "prompt_templates", ["key"])
    op.drop_column("prompt_templates", "version")
