"""Recursive-boundary chunking with overlap.

Strategy (for interviews): split on semantic boundaries first (paragraph,
newline, sentence, word) so chunks rarely cut mid-sentence, then enforce a
max chunk size. A small overlap preserves context across chunk boundaries
so retrieval does not lose references that straddle the edge.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.ingestion.parsers import ParsedDocument

_SEPARATORS = ["\n\n", "\n", ". ", " "]


@dataclass
class Chunk:
    doc_id: str
    filename: str
    index: int
    start: int
    end: int
    page: int
    text: str


def _find_end(text: str, start: int, chunk_size: int) -> int:
    limit = min(len(text), start + chunk_size)
    best = None
    for sep in _SEPARATORS:
        pos = text.rfind(sep, start, limit)
        if pos != -1 and (best is None or pos > best):
            best = pos
    if best is not None and best > start and (best - start) >= chunk_size * 0.5:
        return best
    return limit


def _page_for_offset(pages, offset: int) -> int:
    page = 1
    for p in pages:
        if p.start <= offset:
            page = p.number
        else:
            break
    return page


def chunk_document(doc: ParsedDocument, doc_id: str, chunk_size: int, chunk_overlap: int) -> list[Chunk]:
    text = doc.full_text or ""
    n = len(text)
    chunks: list[Chunk] = []
    if n == 0:
        return chunks
    start = 0
    index = 0
    while start < n:
        end = _find_end(text, start, chunk_size)
        if end <= start:
            end = min(n, start + max(1, chunk_size))
        chunk_text = text[start:end]
        chunks.append(
            Chunk(
                doc_id=doc_id,
                filename=doc.filename,
                index=index,
                start=start,
                end=end,
                page=_page_for_offset(doc.pages, start),
                text=chunk_text,
            )
        )
        index += 1
        if end >= n:
            break
        remaining = n - end
        if remaining <= chunk_overlap:
            chunks.append(
                Chunk(
                    doc_id=doc_id,
                    filename=doc.filename,
                    index=index,
                    start=end,
                    end=n,
                    page=_page_for_offset(doc.pages, end),
                    text=text[end:n],
                )
            )
            break
        next_start = end - chunk_overlap
        if next_start <= start:
            next_start = end
        start = next_start
    return chunks