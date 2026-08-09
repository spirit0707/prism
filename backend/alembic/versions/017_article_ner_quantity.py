from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "017_article_ner_quantity"
down_revision: str | None = "016_label_rubrics_only"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SYSTEM_PROMPT = (
    "Ты извлекаешь именованные сущности из русскоязычных документов.\n\n"
    "Формат ответа (критично):\n"
    "• Верни ровно один JSON-объект. Первая значимая позиция — «{», последняя — «}».\n"
    "• Запрещено: markdown, ``` , пояснения вне JSON, ключи на русском.\n"
    "• Единственное поле верхнего уровня: entities.\n\n"
    "Сущности:\n"
    "• entities — массив до 20 объектов {\"text\": string, \"type\": string}.\n"
    "• text — точная подстрока из блока «Текст статьи» (как в оригинале: регистр, форма слова).\n"
    "• НЕ указывай start/end — только text и type.\n"
    "• type только: PER, ORG, LOC, EVENT, PRODUCT, DATE, MONEY, QUANTITY, OTHER.\n"
    "• PER — люди; ORG — организации; LOC — места; EVENT — события; "
    "PRODUCT — товары/сервисы/бренды; DATE — даты и периоды; "
    "MONEY — денежные суммы и валюты («5 млн руб.», «$100»); "
    "QUANTITY — количества и единицы без валюты («200 человек», «5 км», «3 года»); "
    "OTHER — при сомнении.\n"
    "• Только факты из текста; не дублируй; не выдумывай."
)

_USER_TEMPLATE = (
    "Типы: PER (люди), ORG (организации), LOC (география), EVENT (события), "
    "PRODUCT (товары/сервисы), DATE (даты), MONEY (суммы/валюты), "
    "QUANTITY (количества, единицы, размеры), OTHER.\n\n"
    "Пример 1.\n"
    "Текст: 10 июня Apple показала MacBook в Калифорнии; выручка выросла на 15%. "
    "В компании работают 200 человек.\n"
    '{"entities":['
    '{"text":"10 июня","type":"DATE"},'
    '{"text":"Apple","type":"ORG"},'
    '{"text":"MacBook","type":"PRODUCT"},'
    '{"text":"Калифорнии","type":"LOC"},'
    '{"text":"15%","type":"MONEY"},'
    '{"text":"200 человек","type":"QUANTITY"}'
    "]}\n\n"
    "Пример 2.\n"
    "Текст: В Москве на заседании МИД РФ делегации договорились.\n"
    '{"entities":['
    '{"text":"Москве","type":"LOC"},'
    '{"text":"МИД РФ","type":"ORG"}'
    "]}\n\n"
    "Пример 3 (пустой список, если сущностей нет).\n"
    "Текст: Обзор погоды без имён и дат.\n"
    '{"entities":[]}\n\n'
    "---\n"
    "Заголовок: {title}\n\n"
    "Текст статьи:\n{text}\n\n"
    "Ответь одним JSON с ключом entities (массив объектов text+type). Без markdown."
)


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        text(
            """
            UPDATE prompt_templates
            SET is_active = false, updated_at = NOW()
            WHERE key = 'article_ner' AND is_active = true
            """
        )
    )
    bind.execute(
        text(
            """
            INSERT INTO prompt_templates (key, version, system_prompt, user_template, is_active, created_at, updated_at)
            SELECT
                'article_ner',
                COALESCE(MAX(version), 0) + 1,
                :sp,
                :ut,
                true,
                NOW(),
                NOW()
            FROM prompt_templates
            WHERE key = 'article_ner'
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
            WHERE key = 'article_ner'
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
                WHERE key = 'article_ner'
                ORDER BY version DESC
                LIMIT 1
            )
            """
        )
    )
