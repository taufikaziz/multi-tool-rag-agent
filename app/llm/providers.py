"""LLM providers: OpenAI (komersial), Ollama (Llama lokal), Simulated (offline)."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from abc import ABC, abstractmethod
from typing import AsyncIterator

import httpx

logger = logging.getLogger(__name__)


class LLMUnavailableError(RuntimeError):
    """Raised when a provider cannot produce a response (auth/rate/network)."""


class LLMProvider(ABC):
    name: str = "provider"

    def available(self) -> bool:
        """Cheap check whether this provider is likely usable (no network)."""
        return True

    @abstractmethod
    async def generate(self, prompt: str) -> str: ...

    @abstractmethod
    async def stream(self, prompt: str) -> AsyncIterator[str]: ...


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, api_key: str | None = None, model: str = "gpt-4o-mini", base_url: str | None = None) -> None:
        self._api_key = api_key or os.getenv("OPENAI_API_KEY")
        self._model = model
        self._base_url = base_url
        self._client = None

    def available(self) -> bool:
        return bool(self._api_key)

    def _get_client(self):
        if self._client is None:
            from openai import AsyncOpenAI

            kwargs = {"api_key": self._api_key, "timeout": 15.0, "max_retries": 0}
            if self._base_url:
                kwargs["base_url"] = self._base_url
            self._client = AsyncOpenAI(**kwargs)
        return self._client

    async def generate(self, prompt: str) -> str:
        try:
            resp = await self._get_client().chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=800,
            )
            return resp.choices[0].message.content or ""
        except Exception as exc:
            raise LLMUnavailableError(f"openai failed: {exc}") from exc

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        try:
            stream = await self._get_client().chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=800,
                stream=True,
            )
            async for chunk in stream:
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
        except Exception as exc:
            raise LLMUnavailableError(f"openai stream failed: {exc}") from exc


class OllamaProvider(LLMProvider):
    """Local Llama via Ollama (fallback when API komersial gagal / tanpa quota)."""

    name = "ollama"

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama3.2") -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._client = httpx.AsyncClient(base_url=self._base_url, timeout=30.0)
        self._known_ok: bool | None = None

    async def available(self) -> bool:
        if self._known_ok is not None:
            return self._known_ok
        try:
            r = await self._client.get("/api/tags", timeout=2.0)
            self._known_ok = r.status_code == 200
        except Exception:
            self._known_ok = False
        return self._known_ok

    async def generate(self, prompt: str) -> str:
        try:
            r = await self._client.post("/api/generate", json={"model": self._model, "prompt": prompt, "stream": False})
            r.raise_for_status()
            return (r.json().get("response") or "").strip()
        except Exception as exc:
            raise LLMUnavailableError(f"ollama failed: {exc}") from exc

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        try:
            async with self._client.stream(
                "POST", "/api/generate", json={"model": self._model, "prompt": prompt, "stream": True}
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    payload = json.loads(line)
                    token = payload.get("response")
                    if token:
                        yield token
        except Exception as exc:
            raise LLMUnavailableError(f"ollama stream failed: {exc}") from exc


class SimulatedProvider(LLMProvider):
    """Offline stand-in: deterministic output, no network (demo/test)."""

    name = "simulated"

    async def generate(self, prompt: str) -> str:
        return self._build(prompt)

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        text = self._build(prompt)
        for token in text.split(" "):
            yield token + " "
            await asyncio.sleep(0)

    def _build(self, prompt: str) -> str:
        question = ""
        ctx_count = 0
        for line in prompt.splitlines():
            if line.startswith("Question:"):
                question = line[len("Question:"):].strip()
            if line.startswith("[Ctx"):
                ctx_count += 1
        return (
            f"[simulated] Jawaban offline (tanpa LLM eksternal) untuk \"{question[:80]}\". "
            f"Konteks dipakai: {ctx_count} sumber."
        )

class GroqProvider(LLMProvider):
    """Groq API - Llama 3.3 70B Versatile (OpenAI-compatible REST)."""

    name = "groq"

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "llama-3.3-70b-versatile",
        base_url: str = "https://api.groq.com/openai/v1",
        transport=None,
    ) -> None:
        self._api_key = api_key or os.getenv("GROQ_API_KEY")
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=30.0,
            transport=transport,
        )

    def available(self) -> bool:
        return bool(self._api_key)

    async def generate(self, prompt: str) -> str:
        try:
            r = await self._client.post(
                "/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                    "max_tokens": 800,
                    "stream": False,
                },
            )
            r.raise_for_status()
            return (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
        except Exception as exc:
            raise LLMUnavailableError(f"groq failed: {exc}") from exc

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        try:
            async with self._client.stream(
                "POST",
                "/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                    "max_tokens": 800,
                    "stream": True,
                },
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    payload = line[len("data:"):].strip()
                    if payload == "[DONE]":
                        return
                    if not payload:
                        continue
                    data = json.loads(payload)
                    delta = (data.get("choices") or [{}])[0].get("delta", {}).get("content")
                    if delta:
                        yield delta
        except Exception as exc:
            raise LLMUnavailableError(f"groq stream failed: {exc}") from exc