"""Document parsers: extract pages + offsets from PDF/text files."""
from __future__ import annotations

import io
from dataclasses import dataclass


class UnsupportedFormatError(ValueError):
    pass


@dataclass
class Page:
    number: int  # 1-based
    start: int   # char offset of this page within full_text
    text: str


@dataclass
class ParsedDocument:
    filename: str
    full_text: str
    pages: list[Page]


_SUPPORTED_EXT = {".pdf": "pdf", ".txt": "text", ".md": "text", ".markdown": "text", ".rst": "text"}


def _page_offsets(pages_text: list[str]) -> list[Page]:
    pages: list[Page] = []
    start = 0
    for number, text in enumerate(pages_text, start=1):
        pages.append(Page(number=number, start=start, text=text))
        start += len(text)
    return pages


def parse_document(filename: str, data: bytes) -> ParsedDocument:
    ext = filename.lower().rsplit(".", 1)[-1]
    kind = _SUPPORTED_EXT.get(f".{ext}")
    if kind is None:
        raise UnsupportedFormatError(
            f"Unsupported file type '.{ext}'. Supported: {', '.join(sorted(_SUPPORTED_EXT))}"
        )
    if kind == "pdf":
        return _parse_pdf(filename, data)
    return _parse_text(filename, data)


def _parse_pdf(filename: str, data: bytes) -> ParsedDocument:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("pypdf is required to parse PDF files") from exc
    reader = PdfReader(io.BytesIO(data))
    pages_text = []
    for page in reader.pages:
        pages_text.append((page.extract_text() or ""))
    full_text = "".join(pages_text)
    pages = _page_offsets(pages_text)
    return ParsedDocument(filename=filename, full_text=full_text, pages=pages)


def _parse_text(filename: str, data: bytes) -> ParsedDocument:
    for encoding in ("utf-8", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover
        text = data.decode("latin-1", errors="replace")
    pages = _page_offsets([text])
    return ParsedDocument(filename=filename, full_text=text, pages=pages)