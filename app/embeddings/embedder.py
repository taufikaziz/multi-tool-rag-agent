"""Embedding abstraction with a deterministic offline fallback.

Production path uses sentence-transformers (downloaded once, ~80 MB).
When that is unavailable (no network / cold start), the pipeline degrades
to a hashing-based bag-of-words embedder so ingestion/retrieval still run.
Both embedders return L2-normalized vectors, so cosine similarity == dot.
"""
from __future__ import annotations

import hashlib
import logging
import math
import re
from abc import ABC, abstractmethod

from app.config import settings

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class Embedder(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def dim(self) -> int: ...

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]


class HashingEmbedder(Embedder):
    """Deterministic offline fallback: hashed bag-of-words + L2 normalize."""

    def __init__(self, dim: int = 384) -> None:
        self._dim = dim

    @property
    def name(self) -> str:
        return f"hashing-bow-{self._dim}"

    @property
    def dim(self) -> int:
        return self._dim

    @staticmethod
    def _tokens(text: str) -> list[str]:
        return [t for t in _TOKEN_RE.findall(text.lower()) if len(t) > 1]

    @staticmethod
    def _bucket(token: str, dim: int) -> int:
        return int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % dim

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        for tok in self._tokens(text):
            vec[self._bucket(tok, self._dim)] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]


class SentenceTransformerEmbedder(Embedder):
    """Lazy-loaded sentence-transformers model (normalized embeddings)."""

    def __init__(self, model_name: str, device: str = "cpu") -> None:
        self._model_name = model_name
        self._device = device
        self._model = None

    @property
    def name(self) -> str:
        return f"sentence-transformers:{self._model_name.split('/')[-1]}"

    @property
    def dim(self) -> int:
        return self._model.get_sentence_embedding_dimension() if self._model is not None else 0

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading embedding model %s on %s", self._model_name, self._device)
            self._model = SentenceTransformer(self._model_name, device=self._device)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        vectors = model.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)
        return vectors.tolist()


def _build_hashing() -> HashingEmbedder:
    return HashingEmbedder(dim=settings.embedding_dim)


def _st_importable() -> bool:
    import importlib.util

    return importlib.util.find_spec("sentence_transformers") is not None


def get_embedder() -> Embedder:
    provider = getattr(settings, "embeddings_provider", "auto")
    if provider == "hashing":
        logger.info("embedding provider forced: hashing fallback")
        return _build_hashing()
    if provider in ("auto", "st", "sentence-transformers"):
        if not _st_importable():
            if provider == "st" and not settings.embeddings_fallback:
                raise RuntimeError("sentence-transformers tidak terpasang")
            logger.warning("sentence-transformers tidak terpasang; fallback ke hashing")
            return _build_hashing()
        try:
            return SentenceTransformerEmbedder(settings.embeddings_model, settings.embeddings_device)
        except Exception as exc:  # pragma: no cover - depends on runtime env
            if provider == "st" and not settings.embeddings_fallback:
                raise
            logger.warning("Sentence-transformers unavailable (%s); using hashing fallback", exc)
            return _build_hashing()
    return _build_hashing()