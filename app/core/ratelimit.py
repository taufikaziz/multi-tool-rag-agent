"""Sliding-window rate limiter + FastAPI middleware (F14, per session/IP)."""
from __future__ import annotations

import time
from collections import deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class SlidingWindowLimiter:
    """In-memory token-ish sliding window per key (session id or IP)."""

    def __init__(self, max_requests: int, window_seconds: float) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._calls: dict[str, deque] = {}

    def check(self, key: str) -> tuple[bool, int, float]:
        """Return (allowed, remaining, retry_after_seconds)."""
        now = time.monotonic()
        dq = self._calls.get(key)
        if dq is None:
            dq = deque()
            self._calls[key] = dq
        # drop timestamps outside the window
        cutoff = now - self._window
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= self._max:
            retry_after = max(0.0, dq[0] + self._window - now)
            return False, 0, retry_after
        dq.append(now)
        return True, self._max - len(dq), 0.0


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, limiter: SlidingWindowLimiter, enabled: bool = True, prefix: str = "/api") -> None:
        super().__init__(app)
        self._limiter = limiter
        self._enabled = enabled
        self._prefix = prefix

    @staticmethod
    def _key_for(request: Request) -> str:
        session = request.headers.get("x-session-id")
        if session:
            return f"session:{session}"
        client = request.client.host if request.client else "unknown"
        return f"ip:{client}"

    async def dispatch(self, request: Request, call_next):
        if not self._enabled or not request.url.path.startswith(self._prefix):
            return await call_next(request)
        key = self._key_for(request)
        allowed, remaining, retry_after = self._limiter.check(key)
        headers = {
            "X-RateLimit-Limit": str(self._limiter._max),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Key": key.split(":", 1)[0],
        }
        if not allowed:
            headers["Retry-After"] = str(max(1, int(retry_after)))
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Silakan coba lagi setelah jeda."},
                headers=headers,
            )
        response = await call_next(request)
        for name, value in headers.items():
            response.headers[name] = value
        return response