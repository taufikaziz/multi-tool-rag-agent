import time

from app.core.cache import TTLCache


def test_cache_hit_miss_stats():
    c = TTLCache(ttl_seconds=60, max_size=8)
    assert c.get("k") is None
    c.put("k", {"v": 1})
    assert c.get("k") == {"v": 1}
    st = c.stats()
    assert st.hits == 1
    assert st.misses == 1


def test_cache_expiry():
    c = TTLCache(ttl_seconds=0.2, max_size=8)
    c.put("k", 42)
    time.sleep(0.35)
    assert c.get("k") is None
    assert c.stats().evictions >= 1


def test_cache_evicts_oldest_when_full():
    c = TTLCache(ttl_seconds=60, max_size=2)
    c.put("a", 1)
    c.put("b", 2)
    c.put("c", 3)
    assert c.get("a") is None  # evicted (oldest)
    assert c.get("b") == 2
    assert c.get("c") == 3