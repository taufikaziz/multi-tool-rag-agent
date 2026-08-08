"""End-to-end ingestion: parse -> chunk -> embed -> store."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.embeddings.embedder import Embedder
from app.ingestion.chunker import Chunk, chunk_document
from app.ingestion.parsers import UnsupportedFormatError, parse_document
from app.storage.vector_store import VectorStore, new_id

logger = logging.getLogger(__name__)


@dataclass
class DocumentInfo:
    document_id: str
    filename: str
    num_pages: int
    num_chunks: int
    chunk_ids: list[str] = field(default_factory=list)


class IngestionService:
    def __init__(
        self,
        store: VectorStore,
        embedder: Embedder,
        chunk_size: int,
        chunk_overlap: int,
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap

    async def ingest(self, filename: str, data: bytes) -> DocumentInfo:
        doc = parse_document(filename, data)
        if not doc.full_text:
            return DocumentInfo(document_id=new_id(), filename=filename, num_pages=len(doc.pages), num_chunks=0)

        document_id = new_id()
        chunks: list[Chunk] = chunk_document(
            doc, document_id, self._chunk_size, self._chunk_overlap
        )

        vectors = self._embedder.embed_texts([c.text for c in chunks])
        ids = [new_id() for _ in chunks]
        payloads = [
            {
                "document_id": document_id,
                "filename": filename,
                "chunk_index": c.index,
                "page": c.page,
                "start": c.start,
                "end": c.end,
                "content": c.text,
            }
            for c in chunks
        ]
        await self._store.ensure_collection(self._embedder.dim)
        await self._store.upsert(vectors, payloads, ids)
        logger.info("Ingested %s -> %s chunks (%s)", filename, len(chunks), self._store.backend)
        return DocumentInfo(
            document_id=document_id,
            filename=filename,
            num_pages=len(doc.pages),
            num_chunks=len(chunks),
            chunk_ids=ids,
        )
    async def count(self) -> int:  # noqa: D102
        return await self._store.count()  # noqa
