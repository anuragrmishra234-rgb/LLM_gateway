"""OpenAIProvider: what it actually sends upstream.

Uses httpx.MockTransport, so no network call is made: the handler below
receives the exact request the provider would send to OpenAI.
"""
import json

import httpx

from app.providers.openai_provider import OpenAIProvider
from app.schemas.chat import ChatRequest


async def test_stream_always_asks_upstream_for_usage():
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, text="data: [DONE]\n\n")

    provider = OpenAIProvider()
    await provider.aclose()
    provider._client = httpx.AsyncClient(
        base_url="https://api.openai.com", transport=httpx.MockTransport(handler)
    )
    request = ChatRequest(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": "hi"}],
        stream=True,
    )
    chunks = [c async for c in provider.chat_stream(request)]
    await provider.aclose()

    assert sent[0]["stream_options"] == {"include_usage": True}
    assert chunks == ["data: [DONE]\n\n"]
