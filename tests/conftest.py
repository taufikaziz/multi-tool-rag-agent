"""Session-wide env defaults so all tests use the offline path deterministically."""
import os

os.environ.setdefault("STORAGE_BACKEND", "memory")
os.environ.setdefault("EMBEDDINGS_PROVIDER", "hashing")
os.environ.setdefault("LLM_PROVIDER", "simulated")
# Keep rate limiting out of normal test traffic; limiter semantics are unit-tested.
os.environ.setdefault("RATE_LIMIT_MAX_REQUESTS", "100000")