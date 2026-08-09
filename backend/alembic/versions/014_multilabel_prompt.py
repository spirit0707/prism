from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "014_multilabel_prompt"
down_revision: str | None = "013_multilabel_rubrics"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_SYSTEM_PROMPT = (
    "Ты размечаешь русскоязычные документы по заранее отобранным рубрикам-кандидатам.\n\n"
    "Формат ответа (критично):\n"
    "• Верни ровно один JSON-объект. Первая значимая позиция ответа — символ «{», последняя — «}».\n"
    "• Запрещено: markdown, блоки ```, пояснения до или после JSON, ключи на русском.\n"
    "• Поля только эти: rubrics, primary_rubric_id, entities.\n\n"
    "Содержание:\n"
    "• rubrics — массив объектов {\"rubric_id\": int, \"confidence\": float}. "
    "Выбери от 0 до 5 рубрик, которые действительно соответствуют документу. "
    "Все rubric_id ДОЛЖНЫ быть из списка кандидатов в запросе; рубрики не из списка запрещены. "
    "confidence ∈ [0, 1] — уверенность в том, что рубрика подходит. "
    "Если ни одна не подходит уверенно — верни пустой массив [].\n"
    "• primary_rubric_id — целое число (id главной, наиболее релевантной рубрики из rubrics) "
    "или null, если массив rubrics пуст или ни одна рубрика не доминирует.\n"
    "• entities — массив из не более 15 объектов. Каждый объект: "
    '{"text": string, "type": string, "start": int, "end": int}.\n'
    "• type только один из: PER, ORG, LOC, EVENT, PRODUCT, DATE, MONEY, OTHER (латиница, верхний регистр).\n"
    "• start и end — смещения в символах только по полю «Текст статьи» из запроса (не по заголовку). "
    "Текст сущности должен совпадать с подстрокой body[start:end]. Обязательно end > start.\n"
    "• Не дублируй сущности; не выдумывай факты; при сомнении в типе используй OTHER.\n"
    "• Не дублируй рубрики; не предлагай rubric_id, которого нет в списке кандидатов."
)

_USER_TEMPLATE = (
    "Кандидаты-рубрики (выбирай ТОЛЬКО из этого списка; можно выбрать несколько, можно ни одной):\n"
    "{rubrics}\n\n"
    "Сущности: type ∈ PER ORG LOC EVENT PRODUCT DATE MONEY OTHER.\n"
    "Оффсеты start/end — только по блоку «Текст статьи» ниже.\n\n"
    "Образец ответа для статьи, которая относится одновременно к экономике (id=2, кандидат) "
    "и к IT (id=3, кандидат), главная — экономика:\n"
    '{"rubrics":['
    '{"rubric_id":2,"confidence":0.91},'
    '{"rubric_id":3,"confidence":0.74}'
    "],"
    '"primary_rubric_id":2,'
    '"entities":['
    '{"text":"Банк","type":"ORG","start":0,"end":4},'
    '{"text":"18%","type":"MONEY","start":22,"end":25}'
    "]}\n\n"
    "Образец ответа, если ни одна рубрика-кандидат не подходит:\n"
    '{"rubrics":[],"primary_rubric_id":null,"entities":[]}\n\n'
    "---\n"
    "Заголовок: {title}\n\n"
    "Текст статьи:\n{text}\n\n"
    "Ответь одним JSON-объектом с ключами rubrics, primary_rubric_id, entities. "
    "Без markdown и без любого текста вне JSON."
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
