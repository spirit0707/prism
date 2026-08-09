from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "012_revert_ner_eight_types"
down_revision: str | None = "011_ner_percent_quantity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SYSTEM_PROMPT = (
    "Ты размечаешь русскоязычные новости.\n\n"
    "Формат ответа (критично):\n"
    "• Верни ровно один JSON-объект. Первая значимая позиция ответа — символ «{», последняя — «}».\n"
    "• Запрещено: markdown, блоки ```, пояснения до или после JSON, ключи на русском.\n"
    "• Поля только эти: rubric_id, confidence, entities.\n\n"
    "Содержание:\n"
    "• rubric_id — целое число из списка рубрик в запросе или null, если ни одна рубрика не подходит по смыслу.\n"
    "• confidence — число от 0 до 1 (уверенность в выбранной рубрике).\n"
    "• entities — массив из не более 15 объектов. Каждый объект: "
    '{"text": string, "type": string, "start": int, "end": int}.\n'
    "• type только один из: PER, ORG, LOC, EVENT, PRODUCT, DATE, MONEY, OTHER (латиница, верхний регистр).\n"
    "• start и end — смещения в символах только по полю «Текст статьи» из запроса (не по заголовку). "
    "Текст сущности должен совпадать с подстрокой body[start:end]. Обязательно end > start.\n"
    "• Не дублируй сущности; не выдумывай факты; при сомнении в типе используй OTHER."
)

_USER_TEMPLATE = (
    "Рубрики (выбери один id из списка или null):\n{rubrics}\n\n"
    "Сущности: type ∈ PER ORG LOC EVENT PRODUCT DATE MONEY OTHER.\n"
    "Оффсеты start/end — только по блоку «Текст статьи» ниже.\n\n"
    "Образец ответа (одна строка текста статьи «Банк поднял ставку до 18%.»):\n"
    '{"rubric_id":null,"confidence":0.55,'
    '"entities":['
    '{"text":"Банк","type":"ORG","start":0,"end":4},'
    '{"text":"18%","type":"MONEY","start":22,"end":25}'
    "]}\n\n"
    "---\n"
    "Заголовок: {title}\n\n"
    "Текст статьи:\n{text}\n\n"
    "Ответь одним JSON-объектом с ключами rubric_id, confidence, entities. "
    "Без markdown и без любого текста вне JSON."
)


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        text(
            """
            UPDATE prompt_templates AS pt
            SET system_prompt = :sp, user_template = :ut, updated_at = NOW()
            FROM (
                SELECT id FROM prompt_templates
                WHERE key = 'article_labeling' AND is_active = true
                ORDER BY version DESC
                LIMIT 1
            ) AS active
            WHERE pt.id = active.id
            """
        ),
        {"sp": _SYSTEM_PROMPT, "ut": _USER_TEMPLATE},
    )


def downgrade() -> None:
    pass
