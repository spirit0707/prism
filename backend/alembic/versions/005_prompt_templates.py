from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "005_prompt_templates"
down_revision: str | None = "004_rubric_descriptions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "prompt_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(length=64), nullable=False, unique=True),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column("user_template", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    prompt_templates = sa.table(
        "prompt_templates",
        sa.column("key", sa.String),
        sa.column("system_prompt", sa.Text),
        sa.column("user_template", sa.Text),
        sa.column("is_active", sa.Boolean),
    )

    op.bulk_insert(
        prompt_templates,
        [
            {
                "key": "article_labeling",
                "system_prompt": (
                    "Ты — эксперт по разметке русскоязычных новостей.\n"
                    "Верни строго один JSON-объект ПО СХЕМЕ, без markdown, без комментариев.\n"
                    "Требования:\n"
                    "1) Выбери ровно одну rubric_id из списка или null.\n"
                    "2) confidence в диапазоне [0,1].\n"
                    "3) entities: только фактические сущности из текста, без выдумок.\n"
                    "4) type сущности только из набора: PER, ORG, LOC, EVENT, PRODUCT, OTHER.\n"
                    "5) Для каждой сущности укажи start/end оффсеты по тексту статьи.\n"
                    "6) Не дублируй сущности, приводи text в естественном виде как в статье."
                ),
                "user_template": (
                    "Доступные рубрики:\n{rubrics}\n\n"
                    "Типы сущностей: PER (люди), ORG (организации), LOC (локации), EVENT, PRODUCT, OTHER.\n\n"
                    "Few-shot примеры:\n"
                    "Пример 1 (технологии):\n"
                    "Вход: Заголовок: Apple представила новые MacBook на WWDC.\n"
                    "Текст: Компания Apple показала обновленные ноутбуки в Калифорнии.\n"
                    "Выход: {\"rubric_id\": 3, \"confidence\": 0.91, "
                    "\"entities\": [{\"text\":\"Apple\",\"type\":\"ORG\",\"start\":9,\"end\":14},"
                    "{\"text\":\"MacBook\",\"type\":\"PRODUCT\",\"start\":34,\"end\":41},"
                    "{\"text\":\"WWDC\",\"type\":\"EVENT\",\"start\":45,\"end\":49},"
                    "{\"text\":\"Калифорнии\",\"type\":\"LOC\",\"start\":83,\"end\":93}]}\n\n"
                    "Пример 2 (политика):\n"
                    "Вход: Заголовок: В МИД РФ сообщили о встрече в Москве.\n"
                    "Текст: Делегации обсудили новые соглашения.\n"
                    "Выход: {\"rubric_id\": 1, \"confidence\": 0.76, "
                    "\"entities\": [{\"text\":\"МИД РФ\",\"type\":\"ORG\",\"start\":2,\"end\":8},"
                    "{\"text\":\"Москве\",\"type\":\"LOC\",\"start\":33,\"end\":39}]}\n\n"
                    "Пример 3 (нет подходящей рубрики):\n"
                    "Вход: Заголовок: Локальный фестиваль открылся в парке.\n"
                    "Текст: Небольшое городское событие без связи с заданными рубриками.\n"
                    "Выход: {\"rubric_id\": null, \"confidence\": 0.28, "
                    "\"entities\": [{\"text\":\"фестиваль\",\"type\":\"EVENT\",\"start\":8,\"end\":17}]}\n\n"
                    "Заголовок: {title}\n\n"
                    "Текст:\n{text}\n"
                ),
                "is_active": True,
            }
        ],
    )


def downgrade() -> None:
    op.drop_table("prompt_templates")
