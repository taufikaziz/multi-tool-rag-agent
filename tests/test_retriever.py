"""Unit tests for embedder-aware threshold and retrieval dedupe."""
from __future__ import annotations

import asyncio

from app.embeddings.embedder import HashingEmbedder
from app.retrieval.retriever import Retriever
from app.storage.vector_store import MemoryStore


class DenseFakeEmbedder:
    """Mimics a sentence-transformers model (semantic/dense embedder)."""

    name = "sentence-transformers:all-MiniLM-L6-v2"
    dim = 1024

    def embed_texts(self, texts):
        return [[0.0] * self.dim for _ in texts]


def test_default_threshold_hashing_is_lower():
    retriever = Retriever(MemoryStore(), HashingEmbedder(dim=64))
    assert retriever.default_threshold() < 0.30


def test_default_threshold_dense_uses_config():
    retriever = Retriever(MemoryStore(), DenseFakeEmbedder())
    assert retriever.default_threshold() >= 0.30


def test_search_dedupes_duplicate_chunks():
    async def run():
        store = MemoryStore()
        embedder = HashingEmbedder(dim=64)
        text = "Karyawan berhak atas 20 hari cuti tahunan berbayar per tahun."
        vectors = embedder.embed_texts([text, text])
        payloads = [
            {"filename": "guide.md", "content": text, "page": 1},
            {"filename": "guide.md", "content": text, "page": 1},
        ]
        await store.upsert(vectors, payloads, ["a", "b"])
        hits = await Retriever(store, embedder).search("cuti tahunan", 5, 0.0)
        return hits, text

    hits, text = asyncio.run(run())
    assert len(hits) == 1
    assert hits[0].content == text
