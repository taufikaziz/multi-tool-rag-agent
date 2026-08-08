import os

os.environ.setdefault("STORAGE_BACKEND", "memory")
os.environ.setdefault("EMBEDDINGS_PROVIDER", "hashing")
os.environ.setdefault("LLM_PROVIDER", "extractive")

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        _ingest_doc(c)
        yield c


def _ingest_doc(client):
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(base, "sample_data", "sample_guide.md"), "rb") as fh:
        content = fh.read()
    r = client.post("/api/upload", content=content, params={"filename": "sample_guide.md"})
    assert r.status_code == 200, r.text


def _tools(out):
    return [s.get("tool") for s in (out.get("steps") or [])]


def test_agent_math(client):
    out = client.post("/api/agent", json={"query": "3 * (4 + 2) = 18?"}).json()
    assert out["status"] == "done"
    assert "calculator" in _tools(out)


def test_agent_rag(client):
    out = client.post("/api/agent", json={"query": "what is the annual leave policy?"}).json()
    assert out["status"] == "done"
    tools = _tools(out)
    assert "rag_search" in tools
    assert "sample_guide.md" in (out.get("result") or {}).get("answer", "")


def test_agent_multi_step_chain(client):
    out = client.post(
        "/api/agent", json={"query": "Does a purchase of 15000 exceed the approval threshold from the document?"}
    ).json()
    assert out["status"] == "done"
    tools = _tools(out)
    assert tools[:2] == ["rag_search", "calculator"]


def test_agent_human_in_the_loop_web(client):
    out = client.post("/api/agent", json={"query": "cari info terbaru harga minyak"}).json()
    assert out["status"] == "needs_approval"
    tid = out["thread_id"]
    assert out["pending"][0]["tool"] == "web_search"

    denied = client.post("/api/agent/approve", json={"thread_id": tid, "approve": False}).json()
    assert denied["status"] == "done"
    assert "ditolak" in denied["result"]["answer"]

    accepted = client.post("/api/agent", json={"query": "cari berita terbaru"}).json()
    tid2 = accepted["thread_id"]
    ok = client.post("/api/agent/approve", json={"thread_id": tid2, "approve": True}).json()
    assert ok["status"] == "done"
    assert _tools(ok) == ["web_search"]


def test_agent_state_endpoint(client):
    out = client.post("/api/agent", json={"query": "what does the document say about security?"}).json()
    st = client.get(f"/api/agent/{out['thread_id']}").json()
    assert st["status"] == "done"
    assert "query" in st

def test_agent_rag_no_context_falls_back_to_web(client):
    out = client.post("/api/agent", json={"query": "what is the best food in Bali?"}).json()
    assert out["status"] == "needs_approval"
    assert out["pending"][0]["tool"] == "web_search"
    tid = out["thread_id"]

    accepted = client.post("/api/agent/approve", json={"thread_id": tid, "approve": True}).json()
    assert accepted["status"] == "done"
    assert _tools(accepted) == ["rag_search", "web_search"]

    declined = client.post("/api/agent", json={"query": "what is the tallest mountain?"}).json()
    assert declined["status"] == "needs_approval"
    no = client.post("/api/agent/approve", json={"thread_id": declined["thread_id"], "approve": False}).json()
    assert no["status"] == "done"
    assert "rag_search" in _tools(no)
    assert "ditolak" in no["result"]["answer"]
