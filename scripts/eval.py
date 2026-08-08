"""CLI evaluasi offline (F17, pengganti RAGAS).

Contoh:
    $env:STORAGE_BACKEND='memory'
    $env:EMBEDDINGS_PROVIDER='hashing'
    python scripts/eval.py --top-k 4 --use-llm-judge
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.embeddings.embedder import get_embedder  # noqa: E402
from app.eval.evaluator import Evaluator  # noqa: E402
from app.eval.experiment import build_tracker  # noqa: E402
from app.generation.generator import GroundedGenerator  # noqa: E402
from app.ingestion.service import IngestionService  # noqa: E402
from app.retrieval.cached import CachedRetriever  # noqa: E402
from app.core.cache import TTLCache  # noqa: E402
from app.retrieval.retriever import Retriever  # noqa: E402
from app.storage.vector_store import build_store  # noqa: E402

_SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "sample_guide.md"

# (query, expected answer / ground truth)
_DATASET = [
    ("what is the annual leave policy?", "Employees get 20 days of paid annual leave per year."),
    ("what is the budget approval threshold for managers?", "Manager approval is required above 2,500 USD."),
    ("how long are security access logs retained?", "Access logs are retained for 180 days."),
    ("what requires steering committee approval?", "Purchases above 25,000 USD require steering committee approval."),
    ("how often is password rotation performed?", "Password rotation is performed every 90 days."),
]


async def _main(args: argparse.Namespace) -> int:
    embedder = get_embedder()
    store = await build_store()
    if await store.count() == 0:
        ingestion = IngestionService(store, embedder, settings.chunk_size, settings.chunk_overlap)
        await ingestion.ingest(_SAMPLE.name, _SAMPLE.read_bytes())
        print(f"[setup] ingest {_SAMPLE.name}")
    retriever = CachedRetriever(Retriever(store, embedder), TTLCache(60, 256))
    generator = GroundedGenerator(cache=TTLCache(settings.cache_ttl_seconds))
    evaluator = Evaluator(
        retriever,
        generator,
        embedder=embedder,
        top_k=args.top_k,
        use_llm_judge=args.use_llm_judge,
    )
    if args.queries:
        dataset = [(q, None) for q in args.queries]
    else:
        dataset = list(_DATASET)

    summary = await evaluator.evaluate_dataset(dataset)

    params = {
        "llm_provider": settings.llm_provider,
        "embeddings_provider": embedder.name,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "top_k": args.top_k,
        "storage_backend": getattr(store, "backend", "?"),
        "judge": summary.judge,
    }
    run_id = build_tracker().log_run(
        run_name=args.run_name or "eval-batch",
        params=params,
        metrics={k: v for k, v in summary.mean.items() if v is not None},
        artifacts={"report": json.dumps(summary.as_dict(), indent=2, ensure_ascii=False)},
    )
    print(json.dumps({"run_id": run_id, "mean": summary.mean}, indent=2, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="RAG evaluator (offline, non-RAGAS)")
    parser.add_argument("--top-k", type=int, default=settings.top_k)
    parser.add_argument("--use-llm-judge", action="store_true", default=settings.eval_use_llm_judge)
    parser.add_argument("--run-name", default=None)
    parser.add_argument("--queries", nargs="*", default=None)
    args = parser.parse_args()
    try:
        return asyncio.run(_main(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())