from __future__ import annotations

import math
import re
from typing import Any

from pydantic import BaseModel, Field, field_validator

ALLOWED_ENTITY_TYPES = {
    "PER",
    "ORG",
    "LOC",
    "EVENT",
    "PRODUCT",
    "DATE",
    "MONEY",
    "QUANTITY",
    "OTHER",
}
_LEGACY_NER_TYPES = {"PERCENT": "MONEY"}

_PUNCT_EDGE_RE = re.compile(r"^[\s\.,;:!\?\-—–«»\"'`()\[\]]+|[\s\.,;:!\?\-—–«»\"'`()\[\]]+$")
_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
_PREFIX_LEN = 4
_TOKEN_MIN_PREFIX_LEN = 3
_TOKEN_MATCH_RATIO = 0.6


class NerEntityIn(BaseModel):

    text: str = Field(min_length=1, max_length=200)
    type: str

    @field_validator("type")
    @classmethod
    def normalize_type(cls, v: str) -> str:
        return normalize_entity_type(v)


class ResolvedEntity(BaseModel):
    text: str
    type: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)


def normalize_entity_type(v: str) -> str:
    key = _LEGACY_NER_TYPES.get((v or "").upper(), (v or "").upper())
    return key if key in ALLOWED_ENTITY_TYPES else "OTHER"


def _norm_for_match(s: str) -> str:
    return s.replace("ё", "е").replace("Ё", "Е").lower()


def _word_prefix(token: str) -> str:
    norm = _norm_for_match(token)
    if len(norm) <= _PREFIX_LEN:
        return norm
    return norm[:_PREFIX_LEN]


def resolve_entity_offsets(
    text: str, entity_text: str, *, start_from: int = 0
) -> tuple[int, int] | None:
    if not entity_text or not text or start_from >= len(text):
        return None

    hit = text.find(entity_text, start_from)
    if hit >= 0:
        return hit, hit + len(entity_text)

    trimmed = _PUNCT_EDGE_RE.sub("", entity_text)
    if trimmed and trimmed != entity_text:
        hit = text.find(trimmed, start_from)
        if hit >= 0:
            return hit, hit + len(trimmed)

    needle_for_norm = trimmed or entity_text
    needle_norm = _norm_for_match(needle_for_norm)
    if needle_norm:
        text_norm = _norm_for_match(text)
        hit = text_norm.find(needle_norm, start_from)
        if hit >= 0:
            return hit, hit + len(needle_norm)

    return _token_prefix_match(text, needle_for_norm, start_from=start_from)


def _token_prefix_match(
    text: str, needle: str, *, start_from: int = 0
) -> tuple[int, int] | None:
    needle_tokens = [t for t in _TOKEN_RE.findall(needle) if len(t) >= _TOKEN_MIN_PREFIX_LEN]
    if not needle_tokens:
        return None

    needle_prefix_set = {_word_prefix(t) for t in needle_tokens}

    text_tokens: list[tuple[int, int, str]] = []
    for m in _TOKEN_RE.finditer(text):
        token = m.group(0)
        if m.end() <= start_from:
            continue
        if len(token) < _TOKEN_MIN_PREFIX_LEN:
            continue
        text_tokens.append((m.start(), m.end(), _word_prefix(token)))

    if not text_tokens:
        return None

    n = len(needle_tokens)
    required = max(1, math.ceil(n * _TOKEN_MATCH_RATIO))
    window_size = n
    best: tuple[int, int, int] | None = None

    for start_idx in range(len(text_tokens)):
        end_idx = min(len(text_tokens), start_idx + window_size)
        window = text_tokens[start_idx:end_idx]
        matched = [i for i, (_, _, pref) in enumerate(window) if pref in needle_prefix_set]
        if len(matched) < required:
            continue
        span_start = window[matched[0]][0]
        span_end = window[matched[-1]][1]
        if span_start < start_from:
            continue
        if best is None or len(matched) > best[0]:
            best = (len(matched), span_start, span_end)

    if best is None:
        return None
    _, s, e = best
    return s, e


def _overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return not (a[1] <= b[0] or b[1] <= a[0])


def resolve_entities_for_content(
    content: str,
    raw_entities: list[NerEntityIn],
    *,
    max_entities: int = 20,
) -> tuple[list[ResolvedEntity], dict[str, int]]:
    stats = {
        "llm": len(raw_entities),
        "resolved": 0,
        "dropped_empty": 0,
        "dropped_unresolved": 0,
        "dropped_overlap": 0,
    }
    if not content.strip():
        stats["dropped_unresolved"] = stats["llm"]
        return [], stats

    ordered = sorted(raw_entities, key=lambda e: len(e.text.strip()), reverse=True)
    occupied: list[tuple[int, int]] = []
    resolved: list[ResolvedEntity] = []

    for item in ordered:
        if len(resolved) >= max_entities:
            break
        needle = item.text.strip()
        if not needle:
            stats["dropped_empty"] += 1
            continue

        span: tuple[int, int] | None = None
        pos = 0
        while pos < len(content):
            candidate = resolve_entity_offsets(content, needle, start_from=pos)
            if candidate is None:
                break
            s, e = candidate
            if s < pos:
                break
            if not any(_overlaps((s, e), occ) for occ in occupied):
                span = (s, e)
                break
            pos = max(s + 1, pos + 1)

        if span is None:
            stats["dropped_unresolved"] += 1
            continue

        s, e = span
        occupied.append((s, e))
        resolved.append(
            ResolvedEntity(
                text=content[s:e],
                type=item.type,
                start=s,
                end=e,
            )
        )
        stats["resolved"] += 1

    resolved.sort(key=lambda x: x.start)
    return resolved, stats


def entities_to_storage(entities: list[ResolvedEntity]) -> dict[str, Any]:
    return {"entities": [e.model_dump() for e in entities]}
