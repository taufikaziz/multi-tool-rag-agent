"""Retriever wrapper with TTL caching (F15)."""
from __future__ import annotations

from app.core.cache import TTLCache
from app.retrieval.retriever import RetrievedChunk, Retriever


class CachedRetriever:
    def __init__(self, retriever: Retriever, cache: TTLCache) -> None:
        self._inner = retriever
        self._cache = cache

    def default_threshold(self) -> float:
        return self._inner.default_threshold()

    @staticmethod
    def _key(query: str, top_k: int, threshold: float) -> str:
        return f"retr|{query}|{top_k}|{threshold}"

    @staticmethod
    def _serialize(hit: RetrievedChunk) -> dict:
        return {"id": hit.id, "score": hit.score, "content": hit.content, "metadata": hit.metadata}

    async def search(self, query: str, top_k: int, score_threshold: float) -> list[RetrievedChunk]:
        key = self._key(query, top_k, score_threshold)
        cached = self._cache.get(key)
        if cached is not None:
            return [RetrievedChunk(**item) for item in cached]
        hits = await self._inner.search(query, top_k, score_threshold)
        if hits:
            self._cache.put(key, [self._serialize(h) for h in hits])
        return hits
