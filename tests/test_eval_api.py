import os

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(base, "sample_data", "sample_guide.md"), "rb") as fh:
            content = fh.read()
        assert c.post("/api/upload", content=content, params={"filename": "sample_guide.md"}).status_code == 200
        yield c


def test_eval_endpoint(client):
    r = client.post("/api/eval", json={"query": "what is the annual leave policy?"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["answer"]
    assert "metrics" in data
    assert data["metrics"]["overall"] is not None


def test_experiments_endpoint(client):
    r = client.get("/api/experiments?limit=5")
    assert r.status_code == 200
    assert "runs" in r.json()