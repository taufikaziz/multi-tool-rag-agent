"""Retrieve relevant chunks given a query vector."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.config import settings
from app.embeddings.embedder import Embedder
from app.storage.vector_store import VectorStore


@dataclass
class RetrievedChunk:
    id: str
    score: float
    content: str
    metadata: dict = field(default_factory=dict)


class Retriever:
    def __init__(self, store: VectorStore, embedder: Embedder) -> None:
        self._store = store
        self._embedder = embedder

    def default_threshold(self) -> float:
        """Threshold suitable for the active embedder.

        The hashing-BOW embedder only matches exact words, so its cosine scores
        are much lower than for semantic (dense) embeddings. The config default
        (0.30) is tuned for dense models; use a smaller floor for hashing so
        relevant chunks are not dropped before reaching the LLM.
        """
        if self._embedder.name.startswith("hashing"):
            return 0.10
        return settings.score_threshold

    async def search(self, query: str, top_k: int, score_threshold: float) -> list[RetrievedChunk]:
        query_vector = self._embedder.embed_query(query)
        hits = await self._store.search(query_vector, top_k, score_threshold)
        # Re-uploading the same file produces duplicate chunks in the index.
        # Deduplicate by (filename, content), keeping the highest score, so
        # top-k results contain diverse chunks instead of copies.
        best: dict[tuple[str, str], RetrievedHit] = {}
        for h in hits:
            key = (h.metadata.get("filename", ""), h.content)
            prev = best.get(key)
            if prev is None or h.score > prev.score:
                best[key] = h
        unique = sorted(best.values(), key=lambda h: h.score, reverse=True)
        return [
            RetrievedChunk(id=h.id, score=h.score, content=h.content, metadata=h.metadata)
            for h in unique[:top_k]
        ]
