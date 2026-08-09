from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "007_align_labeling_prompt"
down_revision: str | None = "006_prompt_versions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SYSTEM_PROMPT = (
    "Ты — эксперт по разметке русскоязычных новостей.\n"
    "Верни строго один JSON-объект ПО СХЕМЕ, без markdown, без комментариев.\n"
    "Требования:\n"
    "1) Выбери ровно одну rubric_id из списка или null.\n"
    "2) confidence в диапазоне [0,1].\n"
    "3) entities: только фактические сущности из текста, без выдумок.\n"
    "4) type сущности только из набора: PER, ORG, LOC, EVENT, PRODUCT, DATE, MONEY, OTHER.\n"
    "5) Для каждой сущности укажи start/end оффсеты по тексту статьи (поле «Текст» ниже).\n"
    "6) Не дублируй сущности, приводи text в естественном виде как в статье."
)

_USER_TEMPLATE = (
    "Доступные рубрики:\n{rubrics}\n\n"
    "Типы сущностей: PER (люди), ORG (организации), LOC (локации и география), "
    "EVENT (события), PRODUCT (товары/сервисы), DATE (даты и периоды), "
    "MONEY (суммы, проценты, валюты), OTHER.\n\n"
    "Few-shot примеры:\n"
    "Пример 1 (технологии):\n"
    "Вход: Заголовок: Apple представила новые MacBook на WWDC.\n"
    "Текст: 10 июня компания Apple показала MacBook в Калифорнии; прогноз выручки вырос на 15%.\n"
    'Выход: {"rubric_id": 3, "confidence": 0.91, '
    '"entities": ['
    '{"text":"10 июня","type":"DATE","start":0,"end":7},'
    '{"text":"Apple","type":"ORG","start":17,"end":22},'
    '{"text":"MacBook","type":"PRODUCT","start":32,"end":39},'
    '{"text":"Калифорнии","type":"LOC","start":42,"end":52},'
    '{"text":"15%","type":"MONEY","start":79,"end":82}'
    "]}\n\n"
    "Пример 2 (политика):\n"
    "Вход: Заголовок: В МИД РФ сообщили о встрече.\n"
    "Текст: В Москве на заседании МИД РФ делегации договорились.\n"
    'Выход: {"rubric_id": 1, "confidence": 0.76, '
    '"entities": ['
    '{"text":"Москве","type":"LOC","start":2,"end":8},'
    '{"text":"МИД РФ","type":"ORG","start":22,"end":28}'
    "]}\n\n"
    "Пример 3 (нет подходящей рубрики):\n"
    "Вход: Заголовок: Локальный фестиваль открылся в парке.\n"
    "Текст: На фестивале в парке собрались гости.\n"
    'Выход: {"rubric_id": null, "confidence": 0.28, '
    '"entities": [{"text":"фестивале","type":"EVENT","start":3,"end":12}]}\n\n'
    "Заголовок: {title}\n\n"
    "Текст:\n{text}\n"
)


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        text(
            """
            UPDATE prompt_templates
            SET system_prompt = :sp, user_template = :ut, updated_at = NOW()
            WHERE key = 'article_labeling' AND version = 1
            """
        ),
        {"sp": _SYSTEM_PROMPT, "ut": _USER_TEMPLATE},
    )


def downgrade() -> None:
    pass
