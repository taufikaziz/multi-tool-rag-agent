"""Evaluator pipeline (F17): query -> retrieve -> generate -> metrics -> report."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.config import settings
from app.eval.judge import LLMJudge
from app.eval.metrics import compute_metrics
from app.generation.generator import GroundedGenerator
from app.retrieval.retriever import RetrievedChunk

logger = logging.getLogger(__name__)


@dataclass
class EvalRow:
    query: str
    ground_truth: str | None
    retrieved: list[dict] = field(default_factory=list)
    answer: str = ""
    metrics: dict = field(default_factory=dict)


@dataclass
class EvalSummary:
    run_id: str
    n_queries: int
    mean: dict
    rows: list[EvalRow] = field(default_factory=list)
    judge: bool = False

    def as_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "n_queries": self.n_queries,
            "judge": self.judge,
            "mean": self.mean,
            "rows": [
                {
                    "query": r.query,
                    "ground_truth": r.ground_truth,
                    "answer": r.answer[:300],
                    "n_retrieved": len(r.retrieved),
                    "metrics": r.metrics,
                }
                for r in self.rows
            ],
        }


def _mean_metrics(rows: list[EvalRow]) -> dict:
    keys = {"context_precision", "context_recall", "faithfulness", "relevance", "overall"}
    sums = {k: 0.0 for k in keys}
    counts = {k: 0 for k in keys}
    for row in rows:
        for k in keys:
            v = row.metrics.get(k)
            if isinstance(v, (int, float)):
                sums[k] += v
                counts[k] += 1
    out = {}
    for k in keys:
        out[k] = round(sums[k] / counts[k], 4) if counts[k] else None
    return out


class Evaluator:
    def __init__(
        self,
        retriever,
        generator: GroundedGenerator,
        embedder=None,
        top_k: int | None = None,
        use_llm_judge: bool | None = None,
        judge: LLMJudge | None = None,
    ) -> None:
        self._retriever = retriever
        self._generator = generator
        self._embedder = embedder
        self._top_k = top_k or settings.top_k
        self._use_llm_judge = settings.eval_use_llm_judge if use_llm_judge is None else use_llm_judge
        self._judge = judge if judge is not None else (LLMJudge() if self._use_llm_judge else None)

    async def evaluate_query(self, query: str, ground_truth: str | None = None) -> EvalRow:
        hits = await self._retriever.search(query, self._top_k, 0.0)
        answer = await self._generator.generate(query, hits)
        contexts = [h.content for h in hits]
        metrics = compute_metrics(
            query=query,
            contexts=contexts,
            answer=answer.answer,
            ground_truth=ground_truth,
            embed_query=self._embedder.embed_query if self._embedder else None,
            embed_text=lambda t: self._embedder.embed_texts([t])[0] if self._embedder else None,
        )
        if self._judge is not None:
            judge_scores = await self._judge.judge(query, answer.answer, contexts)
            if judge_scores:
                metrics.extras["judge_faithfulness"] = judge_scores.get("faithfulness")
                metrics.extras["judge_relevance"] = judge_scores.get("relevance")
                jv = [v for v in judge_scores.values() if v is not None]
                if jv:
                    metrics.overall = round((metrics.overall + sum(jv) / len(jv)) / 2, 4)
        return EvalRow(
            query=query,
            ground_truth=ground_truth,
            retrieved=[_hit_to_dict(h) for h in hits],
            answer=answer.answer,
            metrics=metrics.as_dict(),
        )

    async def evaluate_dataset(self, dataset: list[tuple[str, str | None]]) -> EvalSummary:
        rows = [await self.evaluate_query(q, gt) for q, gt in dataset]
        return EvalSummary(
            run_id="local",
            n_queries=len(rows),
            mean=_mean_metrics(rows),
            rows=rows,
            judge=self._use_llm_judge,
        )


def _hit_to_dict(hit: RetrievedChunk) -> dict:
    return {
        "id": hit.id,
        "score": hit.score,
        "filename": hit.metadata.get("filename"),
        "page": hit.metadata.get("page"),
        "snippet": hit.content[:200],
    }