"""
Gateway service — the brain between the router and the providers.

Right now it's simple: always use OpenAI.
Phase 4 replaces `_get_provider()` with a router that considers:
  - Which provider the client requested (X-Provider header)
  - Cost vs. quality trade-offs
  - Which providers are healthy (circuit-breaker state)

Keeping provider selection in a service (not in the router) is important:
the router's job is HTTP concerns (parsing, auth, response codes).
The service's job is business logic (which provider? retry? log?).
Mixing them makes both harder to test and change.
"""
from collections.abc import AsyncIterator

from app.providers.base import BaseProvider
from app.providers.openai_provider import OpenAIProvider
from app.schemas.chat import ChatRequest, ChatResponse

# Singleton provider — one shared httpx connection pool for all requests.
# Lazy-initialised so tests that override it don't pay the construction cost.
_default_provider: BaseProvider | None = None


def get_provider() -> BaseProvider:
    """
    FastAPI dependency — returns the active provider.

    Exposing it as a function (not a bare module-level object) means tests can
    override it cleanly using `app.dependency_overrides[get_provider] = ...`
    without monkey-patching module globals.
    """
    global _default_provider
    if _default_provider is None:
        _default_provider = OpenAIProvider()
    return _default_provider


async def close_provider() -> None:
    """Close the shared provider's connection pool. Called on app shutdown."""
    global _default_provider
    if _default_provider is not None:
        await _default_provider.aclose()
        _default_provider = None


async def handle_chat(request: ChatRequest, provider: BaseProvider) -> ChatResponse:
    """
    Route a chat request to the given provider and return the response.
    Phase 5 wraps this call with retry + circuit-breaker logic.
    Phase 7 wraps it with cache lookup/store.
    """
    return await provider.chat(request)


async def handle_chat_stream(
    request: ChatRequest, provider: BaseProvider
) -> AsyncIterator[str]:
    """
    Route a streaming chat request to the given provider and yield SSE chunks.
    """
    async for chunk in provider.chat_stream(request):
        yield chunk
