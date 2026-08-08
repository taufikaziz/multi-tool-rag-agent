"""Optional LLM-as-judge menggunakan provider yang aktif (groq -> ollama -> simulated).

Menggantikan ketergantungan evaluasi ke model tertentu (mis. GPT-4o-mini untuk RAGAS).
Dipanggil hanya bila EVAL_USE_LLM_JUDGE=true; default metrik lokal (tanpa LLM).
"""
from __future__ import annotations

import json
import logging
import re

from app.llm.router import build_llm_router

logger = logging.getLogger(__name__)

_JUDGE_PROMPT = (
    "Anda adalah evaluator jawaban RAG. Nilai jawaban hanya berdasarkan kriteria berikut:\n"
    "1) faithfulness: sejauh mana jawaban didukung oleh konteks yang diberikan (1=sangat tidak, 5=sangat).\n"
    "2) relevance: sejauh mana jawaban menjawab pertanyaan pengguna (1=sangat tidak, 5=sangat).\n"
    "Kembalikan JSON persis: {{\"faithfulness\": 1-5, \"relevance\": 1-5, \"critique\": \"singkat\"}}.\n\n"
    "Konteks:\n{context}\n\nPertanyaan: {query}\n\nJawaban:\n{answer}"
)

_JSON_RE = None


def _parse_scores(text: str) -> dict | None:
    import re

    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except Exception:
        return None
    out = {}
    for key in ("faithfulness", "relevance"):
        val = data.get(key)
        if isinstance(val, (int, float)):
            out[key] = max(0.0, min(1.0, float(val) / 5.0))
    return out or None


class LLMJudge:
    def __init__(self, router=None) -> None:
        self._router = router or build_llm_router(settings.llm_provider)

    async def judge(self, query: str, answer: str, contexts: list[str]) -> dict:
        context = "\n".join(f"Chunk{i + 1}: {c[:600]}" for i, c in enumerate(contexts))
        prompt = _JUDGE_PROMPT.format(context=context, query=query, answer=answer[:1200])
        try:
            text, _provider = await self._router.generate(prompt)
        except Exception as exc:
            logger.warning("LLM judge gagal (%s); pakai metrik lokal", exc)
            return {}
        scores = _parse_scores(text)
        if not scores:
            logger.info("LLM judge tidak mengembalikan skor valid; metrik lokal tetap dipakai")
        return scores or {}