import time
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field

from billiard.exceptions import SoftTimeLimitExceeded
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import delete, select

from app.models import Article, ArticleRubric, ArticleRubricSource, PipelineEvent, PromptTemplate
from app.models.article import ArticleStatus
from app.services.entity_resolver import entities_to_storage, resolve_entities_for_content
from app.services.labeling_control import is_paused
from app.services.ner_extraction import NER_PROMPT_KEY, call_ner_llm
from app.services.ollama_client import OllamaTimeoutError, ollama_generate_json
from app.services.rubric_retrieval import TOP_K, select_candidate_rubrics
from app.workers.celery_app import celery_app
from app.workers.db import session_scope

PAUSE_RETRY_COUNTDOWN_S = 30

PROMPT_KEY = "article_labeling"
NO_ACTIVE_PROMPT_MSG = "No active prompt template for key=article_labeling"
NO_CANDIDATES_MSG = "No rubric candidates from retrieval (check enabled rubrics and embeddings)"

MAX_RUBRICS_PER_ARTICLE = 5
LABEL_TEXT_CHARS = 2500

LABEL_SCHEMA = {
    "type": "object",
    "properties": {
        "rubrics": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "rubric_id": {"type": "integer"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                },
                "required": ["rubric_id", "confidence"],
            },
            "maxItems": MAX_RUBRICS_PER_ARTICLE,
        },
        "primary_rubric_id": {"type": ["integer", "null"]},
    },
    "required": ["rubrics", "primary_rubric_id"],
}


class RubricLabel(BaseModel):
    rubric_id: int
    confidence: float = 0.0

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: float) -> float:
        if v is None:
            return 0.0
        return max(0.0, min(1.0, float(v)))


class LabelOut(BaseModel):
    rubrics: list[RubricLabel] = Field(default_factory=list)
    primary_rubric_id: int | None = None

    def dedup_and_sort_rubrics(self) -> list[RubricLabel]:
        best: dict[int, RubricLabel] = {}
        for r in self.rubrics:
            existing = best.get(r.rubric_id)
            if existing is None or r.confidence > existing.confidence:
                best[r.rubric_id] = r
        return sorted(best.values(), key=lambda r: r.confidence, reverse=True)


@dataclass
class _CandidateRow:
    rubric_id: int
    name: str
    description: str | None
    similarity: float


@dataclass
class _LabelPrep:
    title: str
    content_clean: str
    candidates: list[_CandidateRow] = field(default_factory=list)
    allowed_rubric_ids: set[int] = field(default_factory=set)
    label_system: str = ""
    label_user_template: str = ""
    ner_template: PromptTemplate | None = None
    error: str | None = None
    error_status: str | None = None


def _build_label_user(
    article_title: str,
    content_clean: str,
    rubric_candidates: list[tuple[int, str, str | None]],
    user_template: str,
) -> str:
    rubric_lines = "\n".join(
        f"- {rid}: {name}" + (f" — {desc}" if desc else "")
        for rid, name, desc in rubric_candidates
    ) or "- (нет кандидатов)"
    return (
        user_template.replace("{rubrics}", rubric_lines)
        .replace("{title}", article_title)
        .replace("{text}", content_clean[:LABEL_TEXT_CHARS])
    )


def _format_ner_stats(stats: dict[str, int]) -> str:
    return (
        f"ner llm={stats.get('llm', 0)} resolved={stats.get('resolved', 0)} "
        f"dropped_unresolved={stats.get('dropped_unresolved', 0)} "
        f"dropped_empty={stats.get('dropped_empty', 0)}"
    )


def _load_label_prep(article_id: int) -> _LabelPrep | None:
    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is None or not article.content_clean:
            return None

        candidates = select_candidate_rubrics(session, article, top_k=TOP_K)
        if not candidates:
            return _LabelPrep(
                title=article.title,
                content_clean=article.content_clean,
                error=NO_CANDIDATES_MSG,
                error_status="no_candidates",
            )

        prompt_template = session.execute(
            select(PromptTemplate)
            .where(PromptTemplate.key == PROMPT_KEY)
            .where(PromptTemplate.is_active.is_(True))
            .order_by(PromptTemplate.version.desc())
            .limit(1)
        ).scalar_one_or_none()
        if prompt_template is None:
            return _LabelPrep(
                title=article.title,
                content_clean=article.content_clean,
                error=NO_ACTIVE_PROMPT_MSG,
                error_status="no_prompt",
            )

        ner_template = session.execute(
            select(PromptTemplate)
            .where(PromptTemplate.key == NER_PROMPT_KEY)
            .where(PromptTemplate.is_active.is_(True))
            .order_by(PromptTemplate.version.desc())
            .limit(1)
        ).scalar_one_or_none()

        candidate_rows = [
            _CandidateRow(
                rubric_id=r.id,
                name=r.name,
                description=r.description,
                similarity=sim,
            )
            for r, sim in candidates
        ]

        return _LabelPrep(
            title=article.title,
            content_clean=article.content_clean,
            candidates=candidate_rows,
            allowed_rubric_ids={c.rubric_id for c in candidate_rows},
            label_system=prompt_template.system_prompt.strip(),
            label_user_template=prompt_template.user_template,
            ner_template=ner_template,
        )


def _mark_label_failure(
    article_id: int,
    *,
    started: float,
    status: str,
    error: str,
    article_status: str = ArticleStatus.FAILED,
) -> dict:
    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is not None:
            article.status = article_status
            article.error_message = error[:500]
        session.add(
            PipelineEvent(
                article_id=article_id,
                stage="label",
                status=status,
                error=error[:500],
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        )
    return {"article_id": article_id, "status": article_status}


def _reset_stuck_labeling(article_id: int) -> None:
    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is not None and article.status == "labeling":
            article.status = ArticleStatus.DEDUPED


@celery_app.task(
    name="app.workers.tasks.label.label_article",
    bind=True,
    autoretry_for=(Exception,),
    dont_autoretry_for=(SoftTimeLimitExceeded, OllamaTimeoutError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=2,
    soft_time_limit=900,
    time_limit=960,
)
def label_article(self, article_id: int) -> dict:
    started = time.monotonic()

    if is_paused():
        _reset_stuck_labeling(article_id)
        with session_scope() as session:
            session.add(
                PipelineEvent(
                    article_id=article_id,
                    stage="label",
                    status="paused",
                    latency_ms=0,
                )
            )
        raise self.retry(countdown=PAUSE_RETRY_COUNTDOWN_S, max_retries=None)

    with session_scope() as session:
        article = session.get(Article, article_id)
        if article is None or not article.content_clean:
            return {"article_id": article_id, "skipped": True}
        article.status = "labeling"
        session.add(
            PipelineEvent(
                article_id=article_id,
                stage="label",
                status="started",
                latency_ms=0,
            )
        )

    try:
        prep = _load_label_prep(article_id)
        if prep is None:
            return {"article_id": article_id, "skipped": True}

        if prep.error:
            return _mark_label_failure(
                article_id,
                started=started,
                status=prep.error_status or "error",
                error=prep.error,
            )

        candidate_rows = [(c.rubric_id, c.name, c.description) for c in prep.candidates]
        label_user = _build_label_user(
            prep.title,
            prep.content_clean,
            candidate_rows,
            prep.label_user_template,
        )

        raw = ollama_generate_json(
            system=prep.label_system,
            user=label_user,
            schema=LABEL_SCHEMA,
            timeout_s=90.0,
            retries=2,
            options={
                "num_predict": 384,
                "temperature": 0.1,
                "top_p": 0.85,
                "num_ctx": 4096,
            },
        )

        try:
            parsed = LabelOut.model_validate(raw)
        except ValidationError as e:
            return _mark_label_failure(
                article_id,
                started=started,
                status="invalid_schema",
                error=f"LLM schema validation: {str(e)[:300]}",
            )

        notes: list[str] = []
        deduped = parsed.dedup_and_sort_rubrics()
        valid_rubrics = [r for r in deduped if r.rubric_id in prep.allowed_rubric_ids]
        dropped_ids = [r.rubric_id for r in deduped if r.rubric_id not in prep.allowed_rubric_ids]
        if dropped_ids:
            notes.append(f"LLM вернула rubric_id вне кандидатов retrieval: {dropped_ids}")

        primary_id = parsed.primary_rubric_id
        if primary_id is not None and primary_id not in prep.allowed_rubric_ids:
            notes.append(
                f"primary_rubric_id={primary_id} не в кандидатах retrieval, сброшен в null"
            )
            primary_id = None
        if primary_id is None and valid_rubrics:
            primary_id = valid_rubrics[0].rubric_id

        llm_entities: dict = {"entities": []}
        ner_note: str | None = None
        ner_stats: str | None = None
        ner_started = time.monotonic()

        if prep.ner_template is None:
            ner_note = "article_ner prompt missing"
            ner_stats = "no_prompt"
        else:
            try:
                raw_entities = call_ner_llm(
                    title=prep.title,
                    content_clean=prep.content_clean,
                    prompt_template=prep.ner_template,
                )
                resolved, stats = resolve_entities_for_content(prep.content_clean, raw_entities)
                llm_entities = entities_to_storage(resolved)
                ner_stats = _format_ner_stats(stats)
            except Exception as e:
                ner_note = f"NER failed: {str(e)[:200]}"
                ner_stats = str(e)[:500]

        if ner_note:
            notes.append(ner_note)

        with session_scope() as session:
            session.execute(
                delete(ArticleRubric).where(
                    ArticleRubric.article_id == article_id,
                    ArticleRubric.source.in_(
                        [ArticleRubricSource.LLM, ArticleRubricSource.RETRIEVAL_CANDIDATE]
                    ),
                )
            )

            selected_rubric_ids = {r.rubric_id for r in valid_rubrics}
            for r in valid_rubrics:
                session.add(
                    ArticleRubric(
                        article_id=article_id,
                        rubric_id=r.rubric_id,
                        source=ArticleRubricSource.LLM,
                        confidence=r.confidence,
                    )
                )
            for rank, cand in enumerate(prep.candidates, start=1):
                if cand.rubric_id in selected_rubric_ids:
                    continue
                session.add(
                    ArticleRubric(
                        article_id=article_id,
                        rubric_id=cand.rubric_id,
                        source=ArticleRubricSource.RETRIEVAL_CANDIDATE,
                        confidence=cand.similarity,
                        rank=rank,
                    )
                )

            article = session.get(Article, article_id)
            if article is None:
                return {"article_id": article_id, "skipped": True}

            session.add(
                PipelineEvent(
                    article_id=article_id,
                    stage="label",
                    status="ok",
                    latency_ms=int((time.monotonic() - started) * 1000),
                    error="; ".join(notes) if notes else None,
                )
            )
            if ner_stats is not None:
                session.add(
                    PipelineEvent(
                        article_id=article_id,
                        stage="ner",
                        status="ok" if ner_note is None else "error",
                        error=ner_stats,
                        latency_ms=int((time.monotonic() - ner_started) * 1000),
                    )
                )

            article.llm_rubric_id = primary_id
            article.llm_confidence = valid_rubrics[0].confidence if valid_rubrics else 0.0
            article.llm_entities = llm_entities
            article.error_message = "; ".join(notes) if notes else None
            article.status = ArticleStatus.LABELED

        return {"article_id": article_id, "status": ArticleStatus.LABELED}
    except OllamaTimeoutError as e:
        with session_scope() as session:
            article = session.get(Article, article_id)
            if article is not None:
                article.status = ArticleStatus.FAILED
                article.error_message = str(e)[:200]
            session.add(
                PipelineEvent(
                    article_id=article_id,
                    stage="label",
                    status="timeout",
                    error=str(e)[:200],
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            )
        return {"article_id": article_id, "status": "ollama_timeout"}
    except SoftTimeLimitExceeded:
        with session_scope() as session:
            article = session.get(Article, article_id)
            if article is not None:
                article.status = ArticleStatus.FAILED
                article.error_message = "label timeout (>900s)"
            session.add(
                PipelineEvent(
                    article_id=article_id,
                    stage="label",
                    status="timeout",
                    error="soft_time_limit exceeded",
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            )
        return {"article_id": article_id, "status": "timeout"}
    except Exception as e:
        _reset_stuck_labeling(article_id)
        with session_scope() as session:
            article = session.get(Article, article_id)
            if article is not None:
                article.status = ArticleStatus.DEDUPED
                article.error_message = str(e)[:500]
            session.add(
                PipelineEvent(
                    article_id=article_id,
                    stage="label",
                    status="error",
                    error=str(e)[:500],
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
            )
        raise


STUCK_THRESHOLD_MIN = 20


@celery_app.task(name="app.workers.tasks.label.janitor_stuck_labeling")
def janitor_stuck_labeling() -> dict:
    threshold = datetime.now(timezone.utc) - timedelta(minutes=STUCK_THRESHOLD_MIN)
    with session_scope() as session:
        stuck = session.execute(
            select(Article).where(
                Article.status == "labeling",
                Article.updated_at < threshold,
            )
        ).scalars().all()

        if not stuck:
            return {"reset": 0}

        ids = []
        for article in stuck:
            article.status = ArticleStatus.DEDUPED
            article.error_message = "reset by janitor (stuck in labeling)"
            ids.append(article.id)

    for article_id in ids:
        label_article.delay(article_id)

    return {"reset": len(ids), "ids": ids}
