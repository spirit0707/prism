from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "011_ner_percent_quantity"
down_revision: str | None = "010_universal_sources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENTITY_TYPES = (
    "PER, ORG, LOC, EVENT, PRODUCT, DATE, MONEY, PERCENT, QUANTITY, OTHER"
)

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
    f"• type только один из: {_ENTITY_TYPES} (латиница, верхний регистр).\n"
    "• start и end — смещения в символах только по полю «Текст статьи» из запроса (не по заголовку). "
    "Текст сущности должен совпадать с подстрокой body[start:end]. Обязательно end > start.\n"
    "• Не дублируй сущности; не выдумывай факты; при сомнении в типе используй OTHER.\n\n"
    "Типы сущностей (не смешивай):\n"
    "• PER — люди; ORG — организации; LOC — места и география.\n"
    "• EVENT — события; PRODUCT — продукты и бренды как товар.\n"
    "• DATE — даты и периоды («в 2024 году», «15 марта»).\n"
    "• MONEY — только денежные суммы и валюты («5 млн руб.», «$100», «стоимость 2 млрд»).\n"
    "• PERCENT — проценты и доли в процентах («18%», «на 3 п.п.», «15 процентов»). Не MONEY.\n"
    "• QUANTITY — количества и единицы без валюты («200 человек», «5 км», «3 года», «второй раз»).\n"
    "• OTHER — прочее."
)

_USER_TEMPLATE = (
    "Рубрики (выбери один id из списка или null):\n{rubrics}\n\n"
    "Сущности: type ∈ PER ORG LOC EVENT PRODUCT DATE MONEY PERCENT QUANTITY OTHER.\n"
    "Оффсеты start/end — только по блоку «Текст статьи» ниже.\n\n"
    "Образец ответа (одна строка «Банк поднял ставку до 18%. За год выросло на 200 человек.»):\n"
    '{"rubric_id":null,"confidence":0.55,'
    '"entities":['
    '{"text":"Банк","type":"ORG","start":0,"end":4},'
    '{"text":"18%","type":"PERCENT","start":22,"end":25},'
    '{"text":"200 человек","type":"QUANTITY","start":45,"end":56}'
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
