from collections.abc import Sequence

from alembic import op

revision: str = "004_rubric_descriptions"
down_revision: str | None = "003_mvp_annotations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


DESCRIPTIONS = {
    "Политика": "Внутренняя и внешняя политика, выборы, законы, политические партии, дипломатия",
    "Экономика": "Финансы, рынки, валюты, бизнес, макроэкономика, инфляция, бюджет, налоги",
    "IT и технологии": "Программное обеспечение, искусственный интеллект, гаджеты, IT-компании, кибербезопасность, стартапы",
    "Наука": "Научные исследования и открытия, медицина, биология, физика, космос, климат, образование",
    "Общество": "Социальные темы, демография, повседневная жизнь, миграция, права человека, общественные движения",
    "Культура": "Кино, музыка, литература, театр, искусство, выставки, премии",
    "Спорт": "Спортивные соревнования, футбол, хоккей, олимпиада, спортсмены, турниры",
    "Происшествия": "ЧП, аварии, преступления, катастрофы, пожары, расследования, ДТП",
}


def upgrade() -> None:
    for name, desc in DESCRIPTIONS.items():
        op.execute(
            f"UPDATE rubrics SET description = '{desc.replace("'", "''")}' "
            f"WHERE name = '{name.replace("'", "''")}' AND (description IS NULL OR description = '')"
        )


def downgrade() -> None:
    for name in DESCRIPTIONS:
        op.execute(
            f"UPDATE rubrics SET description = NULL WHERE name = '{name.replace("'", "''")}'"
        )
