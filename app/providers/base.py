"""
BaseProvider — the contract every LLM adapter must satisfy.

Design pattern: Strategy (also called Adapter when bridging incompatible APIs).

Why an Abstract Base Class (ABC)?
- Guarantees all providers expose the same `chat()` method signature.
- The gateway service can call `provider.chat(request)` without knowing
  whether it's talking to OpenAI, Anthropic, or Gemini.
- Makes Phase 4 (adding more providers) a matter of subclassing, not editing.
- Makes testing trivial: a FakeProvider that returns a fixed response is a
  valid BaseProvider.

Interview one-liner:
  "I used the Strategy pattern so the gateway service is decoupled from
  any specific provider. Swapping providers is a config change, not a
  code change."
"""
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.schemas.chat import ChatRequest, ChatResponse


class BaseProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def chat(self, request: ChatRequest) -> ChatResponse:
        """
        Send a chat completion request to the upstream LLM provider.
        Returns a ChatResponse in the canonical OpenAI shape regardless
        of the provider's native response format.
        """
        ...

    @abstractmethod
    async def chat_stream(self, request: ChatRequest) -> AsyncIterator[str]:
        """
        Stream SSE chunks (each formatted as `data: <json>\n\n` or
        `data: [DONE]\n\n`) from the upstream LLM provider.
        """
        ...
        yield ""  # pragma: no cover — makes type-checkers treat this as AsyncIterator

    async def aclose(self) -> None:
        """Override to close any connection pools on shutdown."""
        pass

    def __repr__(self) -> str:
        return f"<Provider name={self.name!r}>"
