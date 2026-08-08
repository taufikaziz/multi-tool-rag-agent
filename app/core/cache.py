"""In-memory TTL cache (F15).

Interface is kept small so it can be swapped for Redis later without
touching callers (get/set/clear/stats).
"""
from __future__ import annotations

import time
import threading
from dataclasses import dataclass
from typing import Any


@dataclass
class CacheStats:
    size: int
    hits: int
    misses: int
    evictions: int


class TTLCache:
    def __init__(self, ttl_seconds: int = 300, max_size: int = 1024) -> None:
        self._ttl = ttl_seconds
        self._max_size = max_size
        self._data: dict[str, tuple[float, Any]] = {}
        self._hits = 0
        self._misses = 0
        self._evictions = 0
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                self._misses += 1
                return None
            expires_at, value = item
            if expires_at < time.monotonic():
                del self._data[key]
                self._evictions += 1
                self._misses += 1
                return None
            self._hits += 1
            return value

    def put(self, key: str, value: Any) -> None:
        with self._lock:
            self._prune_locked()
            self._data[key] = (time.monotonic() + self._ttl, value)

    def _prune_locked(self) -> None:
        now = time.monotonic()
        expired = [k for k, (exp, _v) in self._data.items() if exp < now]
        for k in expired:
            del self._data[k]
            self._evictions += 1
        while len(self._data) >= self._max_size:
            # evict oldest by insertion order
            oldest = next(iter(self._data))
            del self._data[oldest]
            self._evictions += 1

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def stats(self) -> CacheStats:
        with self._lock:
            return CacheStats(
                size=len(self._data),
                hits=self._hits,
                misses=self._misses,
                evictions=self._evictions,
            )

    def __len__(self) -> int:
        return len(self._data)