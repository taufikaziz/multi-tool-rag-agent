"""FastAPI application entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass

import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.agent.service import AgentService
from app.api.routes import Container, router
from app.config import settings
from app.core.cache import TTLCache
from app.core.logging import configure_logging, get_logger
from app.core.ratelimit import RateLimitMiddleware, SlidingWindowLimiter
from app.embeddings.embedder import get_embedder
from app.eval.evaluator import Evaluator
from app.eval.experiment import build_tracker
from app.generation.generator import GroundedGenerator
from app.ingestion.service import IngestionService
from app.retrieval.cached import CachedRetriever
from app.retrieval.retriever import Retriever
from app.storage.vector_store import build_store

logger = get_logger("app")


async def build_container() -> Container:
    embedder = get_embedder()
    store = await build_store()
    cache = TTLCache(settings.cache_ttl_seconds, settings.cache_max_size)
    retriever = CachedRetriever(Retriever(store, embedder), cache)
    generator = GroundedGenerator(cache=cache)
    agent = AgentService(retriever, top_k=3)
    ingestion = IngestionService(store, embedder, settings.chunk_size, settings.chunk_overlap)
    evaluator = Evaluator(retriever, generator, embedder=embedder, top_k=settings.top_k)
    tracker = build_tracker()
    return Container(
        ingestion=ingestion,
        retriever=retriever,
        store_backend=store.backend,
        embedder_name=embedder.name,
        store=store,
        generator=generator,
        agent=agent,
        cache=cache,
        evaluator=evaluator,
        tracker=tracker,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    container = await build_container()
    app.state.container = container
    logger.info(
        "Started: storage=%s embedder=%s", container.store_backend, container.embedder_name
    )
    yield
    await container.store.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Multi-Tool RAG Agent Ã¢â‚¬â€ API",
        description="Phase 1: document ingestion, Qdrant retrieval, grounded answer with citation.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins.split(",") if settings.cors_origins != "*" else ["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    limiter = SlidingWindowLimiter(
        settings.rate_limit_max_requests, settings.rate_limit_window_seconds
    )
    app.add_middleware(
        RateLimitMiddleware,
        limiter=limiter,
        enabled=settings.rate_limit_enabled,
        prefix="/api",
    )
    app.include_router(router, prefix="/api")
    if settings.web_dist_dir and os.path.isdir(settings.web_dist_dir):
        app.mount("/", StaticFiles(directory=settings.web_dist_dir, html=True), name="web")
    return app


app = create_app()