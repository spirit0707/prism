from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.services.ollama_client import ollama_generate_json

DOC_CHARS = 1000

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "sources_used": {"type": "array", "items": {"type": "integer"}},
        "has_answer": {"type": "boolean"},
    },
    "required": ["answer", "sources_used", "has_answer"],
}

SYSTEM_PROMPT = (
    "Ты — ассистент-аналитик новостей. Отвечай на вопрос пользователя на основе "
    "ТОЛЬКО предоставленных источников и ничего не придумывай.\n"
    "Правила:\n"
    "1. Используй только факты из источников ниже. Не добавляй знания извне.\n"
    "2. Если вопрос про сущность, организацию, тему или человека — обобщи всё, что "
    "о них известно из источников: упоминания, события, действия, факты, даты. "
    "Прямое определение/расшифровка не обязательны, чтобы дать ответ — достаточно "
    "релевантных фактов.\n"
    "3. После каждого утверждения ставь сноску с номером источника, например [1] или [2][3]. "
    "Заголовок источника — это тоже факт из источника, его можно использовать.\n"
    "4. В поле sources_used перечисли номера источников, которые реально использовал.\n"
    "5. has_answer=false ставь ТОЛЬКО если источники полностью не по теме вопроса. "
    "Если в источниках есть хоть какие-то релевантные факты, упоминания или контекст — "
    "has_answer=true, а в answer изложи, что известно, и честно отметь, чего в источниках нет.\n"
    "6. Отвечай по-русски, кратко и по делу, без воды."
)


@dataclass
class RetrievedDoc:

    n: int
    article_id: int
    title: str
    content_clean: str
    similarity: float
    published_at: datetime | None = None


def _format_date(dt: datetime | None) -> str:
    return dt.strftime("%Y-%m-%d") if dt else "—"


def build_user_prompt(question: str, docs: list[RetrievedDoc]) -> str:
    blocks = []
    for d in docs:
        snippet = (d.content_clean or "").strip()[:DOC_CHARS]
        blocks.append(
            f"[{d.n}] {d.title} ({_format_date(d.published_at)})\n{snippet}"
        )
    sources_block = "\n\n".join(blocks) if blocks else "(источники не найдены)"
    return f"Вопрос: {question}\n\nИсточники:\n{sources_block}"


def generate_answer(question: str, docs: list[RetrievedDoc]) -> dict:
    user = build_user_prompt(question, docs)
    return ollama_generate_json(
        system=SYSTEM_PROMPT,
        user=user,
        schema=ANSWER_SCHEMA,
        timeout_s=180.0,
        retries=1,
        options={
            "num_predict": 800,
            "temperature": 0.2,
            "top_p": 0.9,
            "num_ctx": 8192,
        },
    )
