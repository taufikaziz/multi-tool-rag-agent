"""Vector store abstraction.

QdrantStore talks to a self-hosted Qdrant over its REST API (via httpx).
MemoryStore is a pure-Python in-memory fallback used for tests and when
Qdrant is not reachable, so the pipeline still works without Docker.
"""
from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import httpx
import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)

DISTANCE = "Cosine"


@dataclass
class RetrievedHit:
    id: str
    score: float
    content: str
    metadata: dict = field(default_factory=dict)


class VectorStore(ABC):
    @property
    @abstractmethod
    def backend(self) -> str: ...

    @abstractmethod
    async def ensure_collection(self, dim: int) -> None: ...

    @abstractmethod
    async def upsert(self, vectors: list[list[float]], payloads: list[dict], ids: list[str]) -> int: ...

    @abstractmethod
    async def search(self, vector: list[float], top_k: int, score_threshold: float) -> list[RetrievedHit]: ...

    @abstractmethod
    async def count(self) -> int: ...

    @abstractmethod
    async def clear(self) -> None: ...


# ---------------------------------------------------------------------------
# Qdrant (REST over httpx)
# ---------------------------------------------------------------------------
class QdrantStore(VectorStore):
    def __init__(self, url: str, collection: str) -> None:
        self.url = url.rstrip("/")
        self.collection = collection
        headers = {"api-key": settings.qdrant_api_key} if settings.qdrant_api_key else {}
        self._client = httpx.AsyncClient(base_url=self.url, timeout=10.0, headers=headers)

    @property
    def backend(self) -> str:
        return "qdrant"

    async def health(self) -> bool:
        try:
            r = await self._client.get("/collections")
            return r.status_code == 200
        except Exception:
            return False

    async def ensure_collection(self, dim: int) -> None:
        existing = await self._client.get(f"/collections/{self.collection}")
        if existing.status_code == 200:
            logger.info("Collection %s already exists", self.collection)
            return
        payload = {"vectors": {"size": dim, "distance": DISTANCE}}
        r = await self._client.put(f"/collections/{self.collection}", json=payload)
        r.raise_for_status()
        logger.info("Created collection %s (dim=%s)", self.collection, dim)

    async def upsert(self, vectors, payloads, ids):
        points = [
            {"id": cid, "vector": vec, "payload": pl}
            for cid, vec, pl in zip(ids, vectors, payloads, strict=True)
        ]
        body = {"points": points}
        r = await self._client.put(f"/collections/{self.collection}/points?wait=true", json=body)
        r.raise_for_status()
        return len(points)

    async def search(self, vector, top_k, score_threshold):
        body = {
            "vector": vector,
            "limit": top_k,
            "score_threshold": score_threshold,
            "with_payload": True,
        }
        r = await self._client.post(f"/collections/{self.collection}/points/search", json=body)
        if r.status_code == 404:
            return []  # collection not created yet
        r.raise_for_status()
        out = []
        for hit in r.json().get("result", []):
            payload = hit.get("payload") or {}
            out.append(
                RetrievedHit(
                    id=str(hit.get("id", "")),
                    score=float(hit.get("score", 0.0)),
                    content=payload.get("content", ""),
                    metadata=payload,
                )
            )
        return out

    async def count(self) -> int:
        r = await self._client.post(f"/collections/{self.collection}/points/count", json={"exact": True})
        if r.status_code == 404:
            return 0  # collection not created yet
        r.raise_for_status()
        return int((r.json().get("result") or {}).get("count", 0))

    async def clear(self) -> None:
        await self._client.delete(f"/collections/{self.collection}")

    async def close(self) -> None:
        await self._client.aclose()


# ---------------------------------------------------------------------------
# In-memory fallback
# ---------------------------------------------------------------------------
class MemoryStore(VectorStore):
    def __init__(self) -> None:
        self._vectors: dict[str, np.ndarray] = {}
        self._payloads: dict[str, dict] = {}

    @property
    def backend(self) -> str:
        return "memory"

    async def ensure_collection(self, dim: int) -> None:
        pass

    async def upsert(self, vectors, payloads, ids):
        for cid, vec, pl in zip(ids, vectors, payloads, strict=True):
            arr = np.asarray(vec, dtype=np.float32)
            norm = np.linalg.norm(arr) or 1.0
            self._vectors[cid] = arr / norm
            self._payloads[cid] = pl
        return len(ids)

    async def search(self, vector, top_k, score_threshold):
        q = np.asarray(vector, dtype=np.float32)
        qn = np.linalg.norm(q) or 1.0
        q = q / qn
        scored = []
        for cid, vec in self._vectors.items():
            s = float(q.dot(vec))
            if s >= score_threshold:
                scored.append((s, cid))
        scored.sort(key=lambda x: x[0], reverse=True)
        out = []
        for s, cid in scored[:top_k]:
            pl = self._payloads.get(cid, {})
            out.append(RetrievedHit(id=cid, score=s, content=pl.get("content", ""), metadata=pl))
        return out

    async def count(self) -> int:
        return len(self._vectors)

    async def clear(self) -> None:
        self._vectors.clear()
        self._payloads.clear()

    async def close(self) -> None:
        pass


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------
async def build_store() -> VectorStore:
    backend = settings.storage_backend.lower()
    if backend == "memory":
        logger.warning("storage_backend=memory -> using in-memory store (dev/test only)")
        return MemoryStore()

    store = QdrantStore(settings.qdrant_url, settings.qdrant_collection)
    if backend == "qdrant":
        return store

    # auto
    ok = await store.health()
    if ok:
        logger.info("Qdrant reachable at %s", settings.qdrant_url)
        return store
    await store.close()
    logger.warning(
        "storage_backend=auto but Qdrant not reachable at %s (is Docker running?) "
        "-> falling back to in-memory store",
        settings.qdrant_url,
    )
    return MemoryStore()


def new_id() -> str:
    return uuid.uuid4().hex