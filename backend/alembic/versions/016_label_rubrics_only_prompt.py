from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "016_label_rubrics_only"
down_revision: str | None = "015_article_ner"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SYSTEM_PROMPT = (
    "Ты размечаешь русскоязычные документы по заранее отобранным рубрикам-кандидатам.\n\n"
    "Формат ответа (критично):\n"
    "• Верни ровно один JSON-объект. Первая значимая позиция ответа — символ «{», последняя — «}».\n"
    "• Запрещено: markdown, блоки ```, пояснения до или после JSON, ключи на русском.\n"
    "• Поля только эти: rubrics, primary_rubric_id. Сущности (NER) извлекаются отдельно — не включай entities.\n\n"
    "Содержание:\n"
    "• rubrics — массив объектов {\"rubric_id\": int, \"confidence\": float}. "
    "Выбери от 0 до 5 рубрик, которые действительно соответствуют документу. "
    "Все rubric_id ДОЛЖНЫ быть из списка кандидатов в запросе. "
    "confidence ∈ [0, 1]. Если ни одна не подходит уверенно — верни [].\n"
    "• primary_rubric_id — id главной рубрики из rubrics или null, если rubrics пуст.\n"
    "• Не дублируй рубрики; не предлагай rubric_id вне списка кандидатов."
)

_USER_TEMPLATE = (
    "Кандидаты-рубрики (выбирай ТОЛЬКО из этого списка; можно несколько, можно ни одной):\n"
    "{rubrics}\n\n"
    "Образец: статья про экономику (id=2) и IT (id=3), главная — экономика:\n"
    '{"rubrics":[{"rubric_id":2,"confidence":0.91},{"rubric_id":3,"confidence":0.74}],'
    '"primary_rubric_id":2}\n\n'
    "Образец: ни одна рубрика не подходит:\n"
    '{"rubrics":[],"primary_rubric_id":null}\n\n'
    "---\n"
    "Заголовок: {title}\n\n"
    "Текст статьи:\n{text}\n\n"
    "Ответь одним JSON с ключами rubrics, primary_rubric_id. Без markdown и без entities."
)


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        text(
            """
            UPDATE prompt_templates
            SET is_active = false, updated_at = NOW()
            WHERE key = 'article_labeling' AND is_active = true
            """
        )
    )
    bind.execute(
        text(
            """
            INSERT INTO prompt_templates (key, version, system_prompt, user_template, is_active, created_at, updated_at)
            SELECT
                'article_labeling',
                COALESCE(MAX(version), 0) + 1,
                :sp,
                :ut,
                true,
                NOW(),
                NOW()
            FROM prompt_templates
            WHERE key = 'article_labeling'
            """
        ),
        {"sp": _SYSTEM_PROMPT, "ut": _USER_TEMPLATE},
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        text(
            """
            DELETE FROM prompt_templates
            WHERE key = 'article_labeling'
              AND is_active = true
              AND system_prompt = :sp
            """
        ),
        {"sp": _SYSTEM_PROMPT},
    )
    bind.execute(
        text(
            """
            UPDATE prompt_templates
            SET is_active = true, updated_at = NOW()
            WHERE id = (
                SELECT id FROM prompt_templates
                WHERE key = 'article_labeling'
                ORDER BY version DESC
                LIMIT 1
            )
            """
        )
    )
