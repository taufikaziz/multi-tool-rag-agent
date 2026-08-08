"""Fallback router: mencoba provider utama -> log -> fallback (F9-F10)."""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator

from app.llm.providers import LLMProvider, LLMUnavailableError

logger = logging.getLogger(__name__)


class LLMFallbackRouter:
    """Runs providers in priority order; falls back silently per failure."""

    def __init__(self, providers: list[LLMProvider]) -> None:
        self._providers = providers

    async def _candidates(self) -> list[LLMProvider]:
        usable: list[LLMProvider] = []
        for p in self._providers:
            ok = p.available()
            if asyncio.iscoroutine(ok):
                ok = await ok
            if ok:
                usable.append(p)
        # always keep the last provider as the ultimate offline fallback
        return usable or [self._providers[-1]]

    async def generate(self, prompt: str) -> tuple[str, str]:
        last_error: Exception | None = None
        for p in await self._candidates():
            try:
                text = await p.generate(prompt)
                return text, p.name
            except LLMUnavailableError as exc:
                last_error = exc
                logger.info("provider=%s unavailable (%s); trying next", p.name, exc)
        raise last_error or LLMUnavailableError("semua LLM provider gagal")

    async def stream(self, prompt: str) -> AsyncIterator[tuple[str, str]]:
        """Yield (token, provider_name). Commits to first provider that yields."""
        last_error: Exception | None = None
        for p in await self._candidates():
            try:
                agen = p.stream(prompt)
                first = await anext(agen, None)
                if first is None:
                    continue
                yield first, p.name
                async for token in agen:
                    yield token, p.name
                return
            except LLMUnavailableError as exc:
                last_error = exc
                logger.info("provider %s stream unavailable (%s); trying next", p.name, exc)
        raise last_error or LLMUnavailableError("semua LLM provider gagal streaming")


def build_llm_router(provider_mode: str):
    """Build provider chain from config mode: auto|openai|ollama|simulated."""
    from app.config import settings
    from app.llm.providers import GroqProvider, OpenAIProvider, OllamaProvider, SimulatedProvider

    providers: list[LLMProvider] = []
    if provider_mode in ("auto", "groq"):
        providers.append(
            GroqProvider(
                api_key=settings.groq_api_key,
                model=settings.groq_model,
                base_url=settings.groq_base_url,
            )
        )
    if provider_mode in ("auto", "openai"):
        providers.append(
            OpenAIProvider(
                api_key=settings.openai_api_key,
                model=settings.openai_model,
                base_url=settings.openai_base_url,
            )
        )
    if provider_mode in ("auto", "ollama", "local"):
        providers.append(OllamaProvider(settings.ollama_url, settings.ollama_model))
    providers.append(SimulatedProvider())
    return LLMFallbackRouter(providers)