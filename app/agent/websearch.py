"""Web search sungguhan via Tavily API (gratis); kalau gagal, tool fallback simulasi."""
from __future__ import annotations

import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

TAVILY_ENDPOINT = "https://api.tavily.com/search"


class WebSearchError(RuntimeError):
    """Dilempar kalau pencarian web sungguhan tidak bisa dijalankan."""


class TavilyWebSearch:
    """Tavily Search API - dirancang untuk LLM/RAG, hasilnya ringkas dan bersih."""

    name = "tavily"

    def __init__(self, api_key: str | None = None, max_results: int | None = None) -> None:
        self._api_key = api_key if api_key is not None else settings.tavily_api_key
        self._max_results = max_results if max_results is not None else settings.tavily_max_results
        self._client = httpx.AsyncClient(timeout=15.0)

    @property
    def enabled(self) -> bool:
        return bool(self._api_key)

    async def search(self, query: str) -> str:
        if not self.enabled:
            raise WebSearchError("TAVILY_API_KEY belum di-set")
        try:
            r = await self._client.post(
                TAVILY_ENDPOINT,
                json={
                    "api_key": self._api_key,
                    "query": query,
                    "max_results": self._max_results,
                    "include_answer": True,
                    "search_depth": "basic",
                },
            )
            r.raise_for_status()
        except Exception as exc:
            raise WebSearchError("tavily gagal: {}".format(exc)) from exc
        data = r.json()
        answer = data.get("answer") or ""
        results = data.get("results") or []
        lines = []
        if answer:
            lines.append("Ringkasan: " + answer)
        for item in results[: self._max_results]:
            title = item.get("title") or ""
            url = item.get("url") or ""
            content = (item.get("content") or "")[:200]
            lines.append("- {} | {}".format(title, url))
            if content:
                lines.append("  " + content)
        if not lines:
            return "Pencarian web (Tavily) tidak menemukan hasil."
        return "\n".join(lines)

    async def close(self) -> None:
        await self._client.aclose()
