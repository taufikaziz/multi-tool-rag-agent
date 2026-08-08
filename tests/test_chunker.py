from app.ingestion.chunker import chunk_document
from app.ingestion.parsers import ParsedDocument, Page


def _doc(pages_text):
    pages = []
    start = 0
    for i, t in enumerate(pages_text, start=1):
        pages.append(Page(number=i, start=start, text=t))
        start += len(t)
    full = "".join(pages_text)
    return ParsedDocument(filename="t.txt", full_text=full, pages=pages)


def test_multi_chunk_respects_size_and_overlap():
    text = ("The quick brown fox jumps over the lazy dog. " * 30)
    doc = _doc([text])
    chunks = chunk_document(doc, "d1", 200, 40)
    assert len(chunks) >= 2
    assert all(len(c.text) <= 200 for c in chunks)
    # no gaps: each chunk starts no later than previous chunk ends
    for i in range(1, len(chunks)):
        assert chunks[i - 1].end >= chunks[i].start
    # overlap exists somewhere (strict), except the optional final tail chunk
    assert any(chunks[i].start < chunks[i - 1].end for i in range(1, len(chunks)))


def test_single_short_doc_single_chunk():
    doc = _doc(["Just a short note."])
    chunks = chunk_document(doc, "d2", 200, 20)
    assert len(chunks) == 1
    assert chunks[0].text == "Just a short note."
    assert chunks[0].page == 1


def test_page_mapping_second_page():
    p1 = "One. " * 30
    p2 = "Two. " * 30
    doc = _doc([p1, p2])
    chunks = chunk_document(doc, "d3", 120, 40)
    page2_start = len(p1)
    assert any(c.page == 2 for c in chunks if c.start >= page2_start)
    assert all(c.page in (1, 2) for c in chunks)