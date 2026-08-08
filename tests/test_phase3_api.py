import os

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def populated(client):
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(base, "sample_data", "sample_guide.md"), "rb") as fh:
        content = fh.read()
    r = client.post("/api/upload", content=content, params={"filename": "sample_guide.md"})
    assert r.status_code == 200, r.text
    return client


def test_chat_uses_llm_simulated(populated):
    out = populated.post("/api/chat", json={"query": "what is the leave policy?"}).json()
    assert out["provider"] == "simulated"
    assert "[simulated]" in out["answer"]
    assert out["citations"]


def test_chat_stream_sse(populated):
    r = populated.post("/api/chat/stream", json={"query": "budget approval threshold"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    body = r.text
    assert "data: " in body
    assert "data: [DONE]" in body