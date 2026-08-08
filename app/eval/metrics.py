"""Offline, reference-free evaluation metrics (pengganti RAGAS).

Semua metrik deterministik dan tidak butuh LLM eksternal:
- context_precision : seberapa lengkap query tercakup di konteks ter-retrieve.
- context_recall    : seberapa lengkap ground-truth tercakup di konteks (0..1).
- faithfulness      : seberapa besar jawaban tertopang oleh konteks.
- relevance         : kemiripan semantik/lexical antara query dan jawaban.
- overall           : rata-rata berbobot metrik yang tersedia.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_WORD_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def tokenize(text: str) -> set[str]:
    return {t.lower() for t in _WORD_RE.findall(text or "") if len(t) > 1}


@dataclass
class EvalMetrics:
    context_precision: float | None = None
    context_recall: float | None = None
    faithfulness: float | None = None
    relevance: float | None = None
    overall: float = 0.0
    extras: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        base = {
            "context_precision": self.context_precision,
            "context_recall": self.context_recall,
            "faithfulness": self.faithfulness,
            "relevance": self.relevance,
            "overall": round(self.overall, 4),
        }
        base.update(self.extras)
        return base


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def _cosine(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = sum(a * a for a in vec_a) ** 0.5 or 1.0
    nb = sum(b * b for b in vec_b) ** 0.5 or 1.0
    return dot / (na * nb)


def compute_metrics(
    query: str,
    contexts: list[str],
    answer: str,
    ground_truth: str | None = None,
    embed_query=None,
    embed_text=None,
) -> EvalMetrics:
    """embed_query/embed_text: callables returning vector -> lexical semantic relevance."""
    q_tokens = tokenize(query)
    ctx_tokens = set()
    for c in contexts:
        ctx_tokens |= tokenize(c)
    ans_tokens = tokenize(answer)

    context_precision = _ratio(len(q_tokens & ctx_tokens), len(q_tokens))

    context_recall = None
    if ground_truth:
        gt_tokens = tokenize(ground_truth)
        context_recall = _ratio(len(gt_tokens & ctx_tokens), len(gt_tokens))

    faithfulness = _ratio(len(ans_tokens & ctx_tokens), len(ans_tokens))

    relevance = None
    try:
        if embed_query and embed_text and query and answer:
            relevance = max(0.0, _cosine(embed_query(query), embed_text(answer)))
        else:
            relevance = _ratio(len(q_tokens & ans_tokens), len(q_tokens))
    except Exception:
        relevance = None

    scores = [s for s in (context_precision, context_recall, faithfulness, relevance) if s is not None]
    overall = sum(scores) / len(scores) if scores else 0.0
    return EvalMetrics(
        context_precision=round(context_precision, 4),
        context_recall=round(context_recall, 4) if context_recall is not None else None,
        faithfulness=round(faithfulness, 4),
        relevance=round(relevance, 4) if relevance is not None else None,
        overall=round(overall, 4),
    )