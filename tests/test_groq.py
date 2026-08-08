import json

import httpx
import pytest

from app.llm.providers import GroqProvider, SimulatedProvider
from app.llm.router import LLMFallbackRouter, build_llm_router


def _json_body(request: httpx.Request) -> dict:
    return json.loads(request.content)


def _handler(request: httpx.Request) -> httpx.Response:
    body = _json_body(request)
    assert request.url.path.endswith("/chat/completions")
    if body.get("stream"):
        sse = (
            'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"lo"}}]}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, content=sse.encode())
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": "Groq offline answer"}}]},
    )


@pytest.mark.asyncio
async def test_groq_generate_with_mock_transport():
    p = GroqProvider(api_key="test-key", transport=httpx.MockTransport(_handler))
    assert p.available() is True
    text = await p.generate("Question: hi")
    assert text == "Groq offline answer"


@pytest.mark.asyncio
async def test_groq_stream_with_mock_transport():
    p = GroqProvider(api_key="test-key", transport=httpx.MockTransport(_handler))
    toks = [t async for t in p.stream("Question: hi")]
    assert "".join(toks) == "Hello"


def test_groq_unavailable_without_key():
    assert GroqProvider(api_key=None).available() is False


@pytest.mark.asyncio
async def test_router_groq_falls_back_to_simulated():
    router = LLMFallbackRouter([GroqProvider(api_key=None), SimulatedProvider()])
    text, provider = await router.generate("Question: x")
    assert provider == "simulated"
    assert "[simulated]" in text