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
        yield c


def _load(rel):
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(base, rel), "rb") as fh:
        return fh.read()


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["storage_backend"] in ("memory", "qdrant")


def test_upload_retrieve_chat(client):
    content = _load("sample_data/sample_guide.md")
    r = client.post("/api/upload", content=content, params={"filename": "sample_guide.md"})
    assert r.status_code == 200, r.text
    doc = r.json()
    assert doc["num_chunks"] >= 1

    ret = client.post("/api/retrieve", json={"query": "budget approval threshold", "top_k": 5, "threshold": 0.1})
    assert ret.status_code == 200
    results = ret.json()["results"]
    assert len(results) >= 1
    assert all(r["score"] > 0 for r in results)

    chat = client.post("/api/chat", json={"query": "what is the annual leave policy", "threshold": 0.1})
    assert chat.status_code == 200
    payload = chat.json()
    assert payload["answer"]
    assert payload["retrieved"] >= 1
    assert payload["citations"][0]["filename"] == "sample_guide.md"
    assert payload["provider"] in ("extractive", "simulated")


def test_upload_unsupported(client):
    r = client.post("/api/upload", content=b"%PDF-dummy", params={"filename": "x.doc"})
    assert r.status_code == 415

def test_rate_limit_headers_present(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert "x-ratelimit-limit" in r.headers
    assert "x-ratelimit-remaining" in r.headers
def test_clear_index(client):
    content = _load("sample_data/sample_guide.md")
    r = client.post("/api/upload", content=content, params={"filename": "sample_guide_clear.md"})
    assert r.status_code == 200, r.text
    assert client.get("/api/health").json()["indexed_chunks"] > 0

    r = client.post("/api/clear")
    assert r.status_code == 200, r.text
    assert r.json()["indexed_chunks"] == 0

    ret = client.post("/api/retrieve", json={"query": "budget approval", "top_k": 5, "threshold": 0.0})
    assert ret.status_code == 200
    assert ret.json()["results"] == []
