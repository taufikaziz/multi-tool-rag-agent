from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.ratelimit import RateLimitMiddleware, SlidingWindowLimiter


def test_limiter_allows_then_blocks_per_key():
    lim = SlidingWindowLimiter(max_requests=2, window_seconds=60)
    assert lim.check("u1")[0] is True
    assert lim.check("u1")[0] is True
    allowed, remaining, retry_after = lim.check("u1")
    assert allowed is False
    assert remaining == 0
    assert retry_after > 0
    # different key unaffected
    assert lim.check("u2")[0] is True


def test_limiter_window_expires():
    lim = SlidingWindowLimiter(max_requests=1, window_seconds=0.05)
    assert lim.check("u")[0] is True
    assert lim.check("u")[0] is False
    import time

    time.sleep(0.2)
    assert lim.check("u")[0] is True


def test_middleware_returns_429():
    mini = FastAPI()

    @mini.get("/api/ping")
    async def ping():
        return {"ok": True}

    @mini.get("/health")
    async def health():
        return {"ok": True}

    limiter = SlidingWindowLimiter(max_requests=2, window_seconds=60)
    mini.add_middleware(RateLimitMiddleware, limiter=limiter, enabled=True, prefix="/api")

    with TestClient(mini) as c:
        r1 = c.get("/api/ping")
        assert r1.status_code == 200
        assert r1.headers["x-ratelimit-remaining"] == "1"
        r2 = c.get("/api/ping")
        assert r2.status_code == 200
        assert r2.headers["x-ratelimit-remaining"] == "0"
        r3 = c.get("/api/ping")
        assert r3.status_code == 429
        assert "retry-after" in r3.headers
        # non-/api path not limited
        assert c.get("/health").status_code == 200


def test_middleware_session_separate_bucket():
    mini = FastAPI()

    @mini.get("/api/x")
    async def x():
        return {"ok": True}

    limiter = SlidingWindowLimiter(max_requests=1, window_seconds=60)
    mini.add_middleware(RateLimitMiddleware, limiter=limiter, enabled=True, prefix="/api")
    with TestClient(mini) as c:
        assert c.get("/api/x", headers={"x-session-id": "s1"}).status_code == 200
        assert c.get("/api/x", headers={"x-session-id": "s1"}).status_code == 429
        assert c.get("/api/x", headers={"x-session-id": "s2"}).status_code == 200