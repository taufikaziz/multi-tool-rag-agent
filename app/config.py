"""Application configuration loaded from environment / .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    app_name: str = "Multi-Tool RAG Agent"
    env: str = "development"

    # Embedding
    embeddings_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embeddings_provider: str = "auto"  # auto | hashing | st
    embeddings_fallback: bool = True
    embeddings_device: str = "cpu"
    embedding_dim: int = 384  # used by the offline hashing fallback embedder

    # Storage
    storage_backend: str = "auto"  # auto | qdrant | memory
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "documents"
    qdrant_connect_timeout: float = 1.0  # seconds for health ping
    qdrant_api_key: str | None = None  # wajib untuk Qdrant Cloud (free tier)

    # Chunking
    chunk_size: int = 800
    chunk_overlap: int = 120

    # Retrieval
    top_k: int = 4
    score_threshold: float = 0.30
    max_answer_section_tokens: int = 700

    # Generation provider (Phase 3): groq | extractive | auto | openai | ollama | simulated
    llm_provider: str = "groq"  # groq (Llama 3.3 70B Versatile) | auto | openai | ollama | simulated | extractive
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str | None = None
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    llm_system_prompt: str = "You are a helpful RAG assistant. Answer using ONLY the provided context and cite sources as [1], [2], etc."

    # Web search sungguhan (tool web_search di Agent): Tavily - gratis 1.000 kredit/bulan
    tavily_api_key: str | None = None
    tavily_max_results: int = 5

    # Rate limiting (F14)
    rate_limit_enabled: bool = True
    rate_limit_max_requests: int = 30
    rate_limit_window_seconds: int = 60

    # Caching (F15)
    cache_enabled: bool = True
    cache_ttl_seconds: int = 300
    cache_max_size: int = 1024

    # Evaluasi & eksperimen (F16-F18, tanpa RAGAS)
    eval_use_llm_judge: bool = False
    experiment_dir: str = "data/experiments"
    mlflow_enabled: bool = False
    mlflow_tracking_uri: str | None = None

    # Observability
    log_level: str = "INFO"

    # CORS
    cors_origins: str = "*"

    # UI statis (single-container deploy / HF Spaces)
    web_dist_dir: str | None = None

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
