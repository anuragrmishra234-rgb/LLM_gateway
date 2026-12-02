"""
Pydantic models that mirror the OpenAI Chat Completions API schema.

Why model the OpenAI schema exactly?
- Our gateway IS OpenAI-compatible by design — any app using the OpenAI
  Python SDK can point `openai.base_url` at our gateway and it just works.
- Other providers (Anthropic, Gemini) use different schemas; each provider
  adapter (Phase 4) is responsible for translating into this canonical shape.
"""
from __future__ import annotations

import time
import uuid
from typing import List, Literal, Optional

from pydantic import BaseModel


# ── Request models ────────────────────────────────────────────────────────────

class Message(BaseModel):
    role: Literal["system", "user", "assistant", "function", "tool"]
    content: Optional[str] = None   # None is valid for tool-call messages
    name: Optional[str] = None      # used by function-calling messages


class ChatRequest(BaseModel):
    """
    Subset of the OpenAI /v1/chat/completions request body.

    `model_config = {"extra": "allow"}` means unknown fields (e.g. `top_k`,
    `logit_bias`) are stored and passed through to the provider unchanged.
    This is important for forward-compatibility — we don't want the gateway to
    silently drop fields the client sent.
    """
    model: str
    messages: List[Message]
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    stream: Optional[bool] = False
    # `user` lets clients tag requests with their own user ID.
    # We use it in Phase 2 to group usage logs.
    user: Optional[str] = None

    model_config = {"extra": "allow"}


# ── Response models ───────────────────────────────────────────────────────────

class Choice(BaseModel):
    index: int
    message: Message
    finish_reason: Optional[str] = None


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChatResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: List[Choice]
    usage: Optional[Usage] = None

    @classmethod
    def make_mock(
        cls,
        model: str = "gpt-4o-mini",
        content: str = "Hello from mock provider!",
    ) -> "ChatResponse":
        """
        Factory for deterministic test responses.
        Call this instead of constructing a full response dict in every test.
        """
        return cls(
            id=f"chatcmpl-{uuid.uuid4().hex[:12]}",
            object="chat.completion",
            created=int(time.time()),
            model=model,
            choices=[
                Choice(
                    index=0,
                    message=Message(role="assistant", content=content),
                    finish_reason="stop",
                )
            ],
            usage=Usage(prompt_tokens=10, completion_tokens=8, total_tokens=18),
        )
