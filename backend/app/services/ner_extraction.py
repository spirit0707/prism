from __future__ import annotations

from pydantic import BaseModel, Field, ValidationError

from app.models import PromptTemplate
from app.services.entity_resolver import ALLOWED_ENTITY_TYPES, NerEntityIn, normalize_entity_type
from app.services.ollama_client import ollama_generate_json

NER_PROMPT_KEY = "article_ner"
NO_NER_PROMPT_MSG = "No active prompt template for key=article_ner"
NER_TEXT_CHARS = 4000
MAX_NER_ENTITIES = 20

NER_SCHEMA = {
    "type": "object",
    "properties": {
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "type": {
                        "type": "string",
                        "enum": sorted(ALLOWED_ENTITY_TYPES),
                    },
                },
                "required": ["text", "type"],
            },
            "maxItems": MAX_NER_ENTITIES,
        },
    },
    "required": ["entities"],
}


class NerOut(BaseModel):
    entities: list[NerEntityIn] = Field(default_factory=list)


def build_ner_prompts(
    *,
    title: str,
    content_clean: str,
    prompt_template: PromptTemplate,
) -> tuple[str, str]:
    system = prompt_template.system_prompt.strip()
    user = (
        prompt_template.user_template.replace("{title}", title or "")
        .replace("{text}", (content_clean or "")[:NER_TEXT_CHARS])
    )
    return system, user


def call_ner_llm(
    *,
    title: str,
    content_clean: str,
    prompt_template: PromptTemplate,
    timeout_s: float = 90.0,
) -> list[NerEntityIn]:
    system, user = build_ner_prompts(
        title=title, content_clean=content_clean, prompt_template=prompt_template
    )
    raw = ollama_generate_json(
        system=system,
        user=user,
        schema=NER_SCHEMA,
        timeout_s=timeout_s,
        retries=2,
        options={
            "num_predict": 768,
            "temperature": 0.1,
            "top_p": 0.85,
            "num_ctx": 4096,
        },
    )
    try:
        return NerOut.model_validate(raw).entities
    except ValidationError:
        entities: list[NerEntityIn] = []
        for item in raw.get("entities") or []:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            entities.append(
                NerEntityIn(text=text[:200], type=normalize_entity_type(str(item.get("type") or "")))
            )
        return entities
