"""Grounded generation with source citations (F4) + LLM providers (F9-F11).

Strategies:
- extractive : offline, kutipan verbatim dari chunk + sitasi.
- llm        : prompt grounded (konteks + sitasi) -> provider chain
               (openai -> ollama/local -> simulated) dengan fallback otomatis.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import AsyncIterator

from app.config import settings
from app.core.cache import TTLCache
from app.retrieval.retriever import RetrievedChunk

logger = logging.getLogger(__name__)


@dataclass
class Source:
    number: int
    chunk_id: str
    filename: str
    page: int | None
    score: float
    snippet: str


@dataclass
class GroundedAnswer:
    answer: str
    provider: str
    sources: list[Source]


def _sources_from_hits(hits: list[RetrievedChunk], max_chars: int) -> list[Source]:
    return [
        Source(
            number=i,
            chunk_id=h.id,
            filename=h.metadata.get("filename", "unknown"),
            page=h.metadata.get("page"),
            score=h.score,
            snippet=h.content.strip()[:max_chars],
        )
        for i, h in enumerate(hits, start=1)
    ]


def build_grounded_prompt(query: str, hits: list[RetrievedChunk]) -> str:
    lines = []
    for i, h in enumerate(hits, start=1):
        fn = h.metadata.get("filename", "?")
        page = h.metadata.get("page")
        where = f"{fn} halaman {page}" if page is not None else fn
        lines.append(f"[Ctx{i}] [{i}] ({where}): {h.content[:800]}")
    context = "\n\n".join(lines) if lines else "Tidak ada konteks yang relevan."
    return (
        f"{settings.llm_system_prompt}\n\n"
        f"Konteks:\n{context}\n\n"
        f"Question: {query}\n"
        "Answer: (jawab hanya dari konteks, gunakan sitasi seperti [1], [2], ...)"
    )


class GenerationProvider(ABC):
    name: str = "abstract"

    @abstractmethod
    def generate(self, query: str, hits: list[RetrievedChunk], max_chars_per_source: int) -> GroundedAnswer: ...


class ExtractiveProvider(GenerationProvider):
    """Offline: quotes retrieved chunks verbatim with [n] markers."""

    name = "extractive"

    def generate(self, query: str, hits: list[RetrievedChunk], max_chars_per_source: int) -> GroundedAnswer:
        sources = _sources_from_hits(hits, max_chars_per_source)
        sections = [f"[{s.number}] {s.snippet}" for s in sources]
        if not sections:
            answer = (
                f'Tidak ditemukan konteks yang relevan untuk pertanyaan: "{query}". '
                "Upload dokumen terlebih dahulu atau coba pertanyaan lain."
            )
        else:
            answer = "\n\n".join(sections)
        return GroundedAnswer(answer=answer, provider=self.name, sources=sources)


class LLMGroundedStrategy:
    """Runs a grounded prompt through the LLM fallback router."""

    def __init__(self, router) -> None:
        self._router = router

    async def generate(self, query: str, hits: list[RetrievedChunk]) -> GroundedAnswer:
        prompt = build_grounded_prompt(query, hits)
        text, provider = await self._router.generate(prompt)
        return GroundedAnswer(
            answer=text.strip(),
            provider=provider,
            sources=_sources_from_hits(hits, settings.max_answer_section_tokens),
        )

    async def stream(self, query: str, hits: list[RetrievedChunk]) -> AsyncIterator[str]:
        prompt = build_grounded_prompt(query, hits)
        async for token, _provider in self._router.stream(prompt):
            yield token


class GroundedGenerator:
    def __init__(self, cache: TTLCache | None = None) -> None:
        mode = (settings.llm_provider or "extractive").lower()
        self._mode = mode
        if mode == "extractive":
            self._extractive = ExtractiveProvider()
            self._llm = None
        elif mode in ("groq", "auto", "openai", "ollama", "local", "simulated"):
            from app.llm.router import build_llm_router

            self._llm = LLMGroundedStrategy(build_llm_router(mode))
            self._extractive = None
        else:
            raise ValueError(f"llm_provider tidak dikenal: {mode}")
        self._cache = cache
        logger.info("generation mode: %s", mode)

    @property
    def mode(self) -> str:
        return self._mode

    async def generate(self, query: str, hits: list[RetrievedChunk]) -> GroundedAnswer:
        key = self._cache_key(query, hits)
        cached = self._cache.get(key) if self._cache is not None else None
        if cached is not None:
            return self._answer_from_dict(cached)
        if self._llm is not None:
            answer = await self._llm.generate(query, hits)
        else:
            answer = self._extractive.generate(query, hits, settings.max_answer_section_tokens)
        if self._cache is not None:
            self._cache.put(key, self._answer_to_dict(answer))
        return answer

    def _cache_key(self, query: str, hits: list[RetrievedChunk]) -> str:
        ids = ";".join(h.id for h in hits)
        return f"ans|{self._mode}|{query}|{ids}"

    @staticmethod
    def _answer_to_dict(answer: GroundedAnswer) -> dict:
        return {
            "answer": answer.answer,
            "provider": answer.provider,
            "sources": [
                {
                    "number": s.number,
                    "chunk_id": s.chunk_id,
                    "filename": s.filename,
                    "page": s.page,
                    "score": s.score,
                    "snippet": s.snippet,
                }
                for s in answer.sources
            ],
        }

    @classmethod
    def _answer_from_dict(cls, data: dict) -> GroundedAnswer:
        return GroundedAnswer(
            answer=data["answer"],
            provider=data["provider"],
            sources=[Source(**s) for s in data["sources"]],
        )

    async def stream_answer(self, query: str, hits: list[RetrievedChunk]) -> AsyncIterator[str]:
        key = self._cache_key(query, hits)
        cached = self._cache.get(key) if self._cache is not None else None
        if cached is not None:
            text = cached["answer"]
            for token in text.split(" "):
                yield token + " "
            return
        if self._llm is not None:
            async for token in self._llm.stream(query, hits):
                yield token
            return
        answer = self._extractive.generate(query, hits, settings.max_answer_section_tokens)
        yield answer.answer