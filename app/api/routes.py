"""FastAPI routes: health, upload, retrieve, chat."""
from __future__ import annotations

from dataclasses import dataclass

import json

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.eval.evaluator import Evaluator
from app.generation.generator import GroundedGenerator
from app.ingestion.parsers import UnsupportedFormatError
from app.ingestion.service import IngestionService
from app.agent.service import AgentService
from app.retrieval.retriever import Retriever
from app.storage.vector_store import VectorStore

router = APIRouter()


@dataclass
class Container:
    ingestion: IngestionService
    retriever: Retriever
    generator: GroundedGenerator
    agent: AgentService
    store: VectorStore
    cache: object
    evaluator: Evaluator
    tracker: object
    store_backend: str
    embedder_name: str


def _container(request: Request) -> Container:
    return request.app.state.container

def _effective_threshold(c: Container, body: SearchBody) -> float:
    """Threshold dari request, atau default sesuai embedder aktif."""
    if body.threshold is not None:
        return body.threshold
    return c.retriever.default_threshold()

class SearchBody(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=50)
    threshold: float | None = Field(default=None, ge=0.0, le=1.0)


class ChatBody(SearchBody):
    pass


@router.get("/health")
async def health(request: Request) -> dict:
    c = _container(request)
    count = await c.ingestion.count()
    return {
        "status": "ok",
        "service": settings.app_name,
        "storage_backend": c.store_backend,
        "embedder": c.embedder_name,
        "indexed_chunks": count,
        "cache_enabled": settings.cache_enabled,
        "cache": c.cache.stats().__dict__,
        "llm_provider": settings.llm_provider,
        "llm_key_configured": bool(settings.groq_api_key or settings.openai_api_key),
        "rate_limit": {
            "enabled": settings.rate_limit_enabled,
            "max_requests": settings.rate_limit_max_requests,
            "window_seconds": settings.rate_limit_window_seconds,
        },
    }


@router.post("/upload")
async def upload(request: Request, filename: str = Query(default="document.txt")) -> dict:
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Empty request body")
    try:
        info = await _container(request).ingestion.ingest(filename, data)
    except UnsupportedFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc
    return {
        "document_id": info.document_id,
        "filename": info.filename,
        "num_pages": info.num_pages,
        "num_chunks": info.num_chunks,
    }

@router.post("/clear")
async def clear_index(request: Request) -> dict:
    """Hapus seluruh indeks (dipakai tombol reset di UI)."""
    c = _container(request)
    await c.store.clear()
    if c.cache is not None:
        c.cache.clear()
    return {"status": "ok", "indexed_chunks": await c.ingestion.count()}

@router.post("/retrieve")
async def retrieve(body: SearchBody, request: Request) -> dict:
    top_k = body.top_k or settings.top_k
    threshold = _effective_threshold(_container(request), body)
    hits = await _container(request).retriever.search(body.query, top_k, threshold)
    return {
        "query": body.query,
        "top_k": top_k,
        "threshold": threshold,
        "results": [
            {
                "id": h.id,
                "score": round(h.score, 4),
                "content": h.content,
                "filename": h.metadata.get("filename"),
                "page": h.metadata.get("page"),
            }
            for h in hits
        ],
    }


@router.post("/chat")
async def chat(body: ChatBody, request: Request) -> dict:
    c = _container(request)
    top_k = body.top_k or settings.top_k
    threshold = _effective_threshold(c, body)
    hits = await c.retriever.search(body.query, top_k, threshold)
    answer = await c.generator.generate(body.query, hits)
    return {
        "query": body.query,
        "answer": answer.answer,
        "provider": answer.provider,
        "citations": [
            {
                "number": s.number,
                "filename": s.filename,
                "page": s.page,
                "score": round(s.score, 4),
                "snippet": s.snippet[:200],
            }
            for s in answer.sources
        ],
        "retrieved": len(answer.sources),
    }
@router.post("/chat/stream")
async def chat_stream(body: ChatBody, request: Request) -> StreamingResponse:
    c = _container(request)
    top_k = body.top_k or settings.top_k
    threshold = _effective_threshold(c, body)
    hits = await c.retriever.search(body.query, top_k, threshold)

    async def event_source():
        try:
            async for token in c.generator.stream_answer(body.query, hits):
                yield f"data: {json.dumps({'token': token})}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(event_source(), media_type="text/event-stream")

class EvalBody(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    ground_truth: str | None = None


@router.post("/eval")
async def run_eval(body: EvalBody, request: Request) -> dict:
    c = _container(request)
    try:
        row = await c.evaluator.evaluate_query(body.query, body.ground_truth)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Eval failed: {exc}") from exc
    return {
        "query": row.query,
        "answer": row.answer,
        "n_retrieved": len(row.retrieved),
        "metrics": row.metrics,
    }


@router.get("/experiments")
async def list_experiments(request: Request, limit: int = Query(default=5, ge=1, le=50)) -> dict:
    c = _container(request)
    if hasattr(c.tracker, "list_runs"):
        return {"runs": c.tracker.list_runs(limit)}
    return {"runs": []}


class AgentRunBody(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = None


class AgentApproveBody(BaseModel):
    thread_id: str
    approve: bool
    comment: str | None = None


@router.post("/agent")
async def agent_run(body: AgentRunBody, request: Request) -> dict:
    c = _container(request)
    try:
        out = await c.agent.run(body.query, body.thread_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Agent failed: {exc}") from exc
    return out


@router.post("/agent/approve")
async def agent_approve(body: AgentApproveBody, request: Request) -> dict:
    c = _container(request)
    try:
        out = await c.agent.resume(body.thread_id, body.approve, body.comment)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Resume failed: {exc}") from exc
    return out


@router.get("/agent/{thread_id}")
async def agent_state(thread_id: str, request: Request) -> dict:
    st = _container(request).agent.get_state(thread_id)
    if st is None:
        raise HTTPException(status_code=404, detail="Thread tidak ditemukan")
    return st

