"""
OpenAI provider adapter.

OpenAI invented the /v1/chat/completions interface, so this adapter is the
simplest one: the request shape IS already our canonical schema. We just need
to attach the auth header and forward.

Tricky parts:
1. httpx.AsyncClient must be created ONCE and reused across requests.
   Creating a new client per request throws away the TCP connection pool —
   you'd pay a fresh TLS handshake (~100–300 ms) on every call.

2. The timeout split (connect vs. read):
   - connect=5s  : fail fast if the server is unreachable
   - read=30s    : wait up to 30s for a slow model to respond
   Phase 5 makes these configurable and adds retries on top.

3. `raise_for_status()` turns 4xx/5xx into httpx.HTTPStatusError.
   The router catches that and converts it to the appropriate HTTP response.
"""
from collections.abc import AsyncIterator
import httpx

from app.config import settings
from app.providers.base import BaseProvider
from app.schemas.chat import ChatRequest, ChatResponse


class OpenAIProvider(BaseProvider):
    name = "openai"
    # Defined as a class attr so tests can override it easily.
    DEFAULT_BASE_URL = "https://api.openai.com"

    def __init__(self, base_url: str = DEFAULT_BASE_URL) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers={
                "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                "Content-Type": "application/json",
            },
            # 5 s to establish connection; 30 s for the model to respond.
            timeout=httpx.Timeout(30.0, connect=5.0),
        )

    async def chat(self, request: ChatRequest) -> ChatResponse:
        response = await self._client.post(
            "/v1/chat/completions",
            # exclude_none: don't send keys the client didn't set.
            json=request.model_dump(exclude_none=True),
        )
        response.raise_for_status()
        return ChatResponse(**response.json())

    async def chat_stream(self, request: ChatRequest) -> AsyncIterator[str]:
        """
        Stream Server-Sent Events (SSE) from OpenAI line-by-line.

        Tricky parts:
        1. `self._client.stream(...)` keeps the HTTP connection open without
           buffering the entire response body into RAM.
        2. `raise_for_status()` MUST be called before iterating lines — if OpenAI
           returns 429 or 500, we want to raise HTTPStatusError immediately.
        3. OpenAI sends blank lines between SSE events; we only yield non-empty
           `data: ...` lines normalized with `\n\n` framing.
        """
        payload = request.model_dump(exclude_none=True)
        payload["stream"] = True
        # OpenAI only reports token usage in a stream when asked to. We always
        # ask, so every streamed call is logged with real tokens and cost.
        # It arrives as one extra chunk with `choices: []` just before [DONE].
        payload["stream_options"] = {
            **(payload.get("stream_options") or {}),
            "include_usage": True,
        }

        async with self._client.stream(
            "POST", "/v1/chat/completions", json=payload
        ) as response:
            if response.status_code >= 400:
                await response.aread()
                response.raise_for_status()

            async for line in response.aiter_lines():
                if not line:
                    continue
                if line.startswith("data: "):
                    yield f"{line}\n\n"

    async def aclose(self) -> None:
        """Close the connection pool on shutdown (called from lifespan)."""
        await self._client.aclose()
