from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable

from app.services.entity_resolver import normalize_entity_type


def _normalize_entities(value: Any) -> list[tuple[str, str]]:
    if value is None:
        return []
    if isinstance(value, dict):
        items = value.get("entities") or []
    elif isinstance(value, list):
        items = value
    else:
        return []
    out: list[tuple[str, str]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        t = normalize_entity_type(str(it.get("type") or ""))
        text = str(it.get("text") or "").strip()
        if not t or not text:
            continue
        out.append((t, text.casefold()))
    return out


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if (tp + fp) else 0.0
    r = tp / (tp + fn) if (tp + fn) else 0.0
    f = 2 * p * r / (p + r) if (p + r) else 0.0
    return p, r, f


@dataclass
class ClassMetrics:
    label: int | str
    name: str
    support: int
    predicted: int
    tp: int
    fp: int
    fn: int
    precision: float
    recall: float
    f1: float

    def as_dict(self) -> dict:
        return {
            "label": self.label,
            "name": self.name,
            "support": self.support,
            "predicted": self.predicted,
            "tp": self.tp, "fp": self.fp, "fn": self.fn,
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
        }


@dataclass
class RubricMetrics:
    reviewed_total: int
    accuracy: float
    macro_f1: float
    per_class: list[ClassMetrics] = field(default_factory=list)
    confusion: dict[str, dict[str, int]] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "reviewed_total": self.reviewed_total,
            "accuracy": round(self.accuracy, 4),
            "macro_f1": round(self.macro_f1, 4),
            "per_class": [c.as_dict() for c in self.per_class],
            "confusion": self.confusion,
        }


@dataclass
class NerMetrics:
    documents: int
    micro_precision: float
    micro_recall: float
    micro_f1: float
    per_type: list[ClassMetrics] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "documents": self.documents,
            "micro_precision": round(self.micro_precision, 4),
            "micro_recall": round(self.micro_recall, 4),
            "micro_f1": round(self.micro_f1, 4),
            "per_type": [c.as_dict() for c in self.per_type],
        }


def compute_rubric_metrics(
    rows: Iterable[tuple[int | None, int | None]],
    rubric_names: dict[int, str],
) -> RubricMetrics:
    NONE_LABEL = "—"
    pairs = [(p, t) for p, t in rows]
    total = len(pairs)
    if total == 0:
        return RubricMetrics(reviewed_total=0, accuracy=0.0, macro_f1=0.0)

    correct = sum(1 for p, t in pairs if p == t)
    accuracy = correct / total

    classes: set[int | str] = set()
    for p, t in pairs:
        classes.add(p if p is not None else NONE_LABEL)
        classes.add(t if t is not None else NONE_LABEL)

    def name_of(label: int | str) -> str:
        if label == NONE_LABEL:
            return "(нет рубрики)"
        return rubric_names.get(int(label), f"#{label}")

    per_class: list[ClassMetrics] = []
    f1_sum = 0.0
    f1_count = 0
    for label in sorted(classes, key=lambda x: (x == NONE_LABEL, x)):
        tp = sum(1 for p, t in pairs if t == label and p == label)
        fp = sum(1 for p, t in pairs if p == label and t != label)
        fn = sum(1 for p, t in pairs if t == label and p != label)
        support = tp + fn
        predicted = tp + fp
        if support == 0 and predicted == 0:
            continue
        prec, rec, f1 = _prf(tp, fp, fn)
        per_class.append(ClassMetrics(
            label=label, name=name_of(label),
            support=support, predicted=predicted,
            tp=tp, fp=fp, fn=fn,
            precision=prec, recall=rec, f1=f1,
        ))
        if support > 0:
            f1_sum += f1
            f1_count += 1
    macro_f1 = f1_sum / f1_count if f1_count else 0.0

    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for p, t in pairs:
        true_n = name_of(t if t is not None else NONE_LABEL)
        pred_n = name_of(p if p is not None else NONE_LABEL)
        confusion[true_n][pred_n] += 1
    confusion_plain = {k: dict(v) for k, v in confusion.items()}

    return RubricMetrics(
        reviewed_total=total,
        accuracy=accuracy,
        macro_f1=macro_f1,
        per_class=per_class,
        confusion=confusion_plain,
    )


def compute_ner_metrics(
    rows: Iterable[tuple[Any, Any]],
) -> NerMetrics:
    docs = 0
    per_type_tp: dict[str, int] = defaultdict(int)
    per_type_fp: dict[str, int] = defaultdict(int)
    per_type_fn: dict[str, int] = defaultdict(int)
    for llm_raw, human_raw in rows:
        llm = set(_normalize_entities(llm_raw))
        human = set(_normalize_entities(human_raw))
        if not llm and not human:
            continue
        docs += 1
        types = {t for t, _ in llm} | {t for t, _ in human}
        for t in types:
            llm_t = {x for x in llm if x[0] == t}
            human_t = {x for x in human if x[0] == t}
            tp = len(llm_t & human_t)
            fp = len(llm_t - human_t)
            fn = len(human_t - llm_t)
            per_type_tp[t] += tp
            per_type_fp[t] += fp
            per_type_fn[t] += fn

    total_tp = sum(per_type_tp.values())
    total_fp = sum(per_type_fp.values())
    total_fn = sum(per_type_fn.values())
    micro_p, micro_r, micro_f = _prf(total_tp, total_fp, total_fn)

    per_type: list[ClassMetrics] = []
    for t in sorted(set(per_type_tp) | set(per_type_fp) | set(per_type_fn)):
        tp = per_type_tp[t]
        fp = per_type_fp[t]
        fn = per_type_fn[t]
        support = tp + fn
        predicted = tp + fp
        if support == 0 and predicted == 0:
            continue
        p, r, f = _prf(tp, fp, fn)
        per_type.append(ClassMetrics(
            label=t, name=t,
            support=support, predicted=predicted,
            tp=tp, fp=fp, fn=fn,
            precision=p, recall=r, f1=f,
        ))

    return NerMetrics(
        documents=docs,
        micro_precision=micro_p,
        micro_recall=micro_r,
        micro_f1=micro_f,
        per_type=per_type,
    )
