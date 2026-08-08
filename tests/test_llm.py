import asyncio

import pytest

from app.llm.providers import (
    LLMUnavailableError,
    OpenAIProvider,
    SimulatedProvider,
)
from app.llm.router import LLMFallbackRouter
from app.generation.generator import ExtractiveProvider, GroundedGenerator
from app.retrieval.retriever import RetrievedChunk


def test_openai_provider_unavailable_without_key():
    assert OpenAIProvider(api_key=None).available() is False


@pytest.mark.asyncio
async def test_simulated_generate_and_stream():
    p = SimulatedProvider()
    text = await p.generate("Question: hello?")
    assert "simulated" in text
    toks = [t async for t in p.stream("Question: hello?")]
    assert "".join(toks).strip()


@pytest.mark.asyncio
async def test_router_falls_back_to_simulated():
    router = LLMFallbackRouter([OpenAIProvider(api_key=None), SimulatedProvider()])
    text, provider = await router.generate("Question: x\nAnswer:")
    assert provider == "simulated"
    assert "[simulated]" in text


@pytest.mark.asyncio
async def test_router_stream_first_provider():
    from app.llm.providers import SimulatedProvider

    router = LLMFallbackRouter([SimulatedProvider()])
    toks = [tok async for tok, p in router.stream("Question: streamme?")]
    assert toks


def _hits():
    return [
        RetrievedChunk(
            id="c1", score=0.5, content="Leave policy is 20 days.",
            metadata={"filename": "guide.md", "page": 2},
        )
    ]


def test_extractive_provider_grounded():
    p = ExtractiveProvider()
    ans = p.generate("how many days?", _hits(), 300)
    assert ans.answer.startswith("[1]")
    assert ans.sources[0].filename == "guide.md"
    assert ans.sources[0].page == 2


@pytest.mark.asyncio
async def test_grounded_prompt_build():
    from app.generation.generator import build_grounded_prompt

    prompt = build_grounded_prompt("how many days?", _hits())
    assert "[Ctx1]" in prompt
    assert "Question:" in prompt
    assert "guide.md" in prompt