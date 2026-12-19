"""
/v1/chat/completions — the gateway's main public endpoint.

Supports both standard JSON responses (stream=false) and Server-Sent Events
streaming (stream=true).
"""
import json
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_api_key
from app.db.models import APIKey
from app.db.session import get_db
from app.providers.base import BaseProvider
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.gateway import get_provider, handle_chat, handle_chat_stream
from app.services.usage import record_usage

router = APIRouter(prefix="/v1", tags=["Chat Completions"])


def _sse_error_event(message: str, error_type: str = "stream_error") -> str:
    """Format a clean SSE error payload so clients never hang on a broken stream."""
    payload = {"error": {"message": message, "type": error_type}}
    return f"data: {json.dumps(payload)}\n\ndata: [DONE]\n\n"


@router.post(
    "/chat/completions",
    response_model=ChatResponse,
    summary="OpenAI-compatible chat completions",
)
async def chat_completions(
    body: ChatRequest,
    api_key: APIKey = Depends(get_current_api_key),
    provider: BaseProvider = Depends(get_provider),
    db: AsyncSession = Depends(get_db),
):
    """
    Accepts an OpenAI-shaped request, authenticates the gateway API key,
    forwards to the configured provider (streaming or non-streaming),
    logs usage/cost/latency, and returns the response.
    """
    start = time.perf_counter()

    if body.stream:
        # The provider always asks upstream for usage (to log cost). Only pass
        # the usage-only chunk on if the client asked for it too: it has
        # `choices: []`, which breaks clients that read `choices[0]` blindly.
        client_stream_options = getattr(body, "stream_options", None) or {}
        client_wants_usage = bool(client_stream_options.get("include_usage"))

        async def event_stream():
            status_code = 200
            prompt_tokens = 0
            completion_tokens = 0
            total_tokens = 0

            try:
                async for chunk in handle_chat_stream(body, provider):
                    if chunk.startswith("data: ") and not chunk.strip().endswith("[DONE]"):
                        try:
                            data = json.loads(chunk.removeprefix("data: ").strip())
                        except json.JSONDecodeError:
                            data = None
                        if isinstance(data, dict) and data.get("usage"):
                            u = data["usage"]
                            prompt_tokens = u.get("prompt_tokens", 0)
                            completion_tokens = u.get("completion_tokens", 0)
                            total_tokens = u.get("total_tokens", 0)
                            if not data.get("choices") and not client_wants_usage:
                                continue
                    yield chunk

            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                yield _sse_error_event(
                    f"Provider error ({status_code}): {exc.response.text}",
                    error_type="provider_error",
                )
            except (httpx.RequestError, httpx.StreamError) as exc:
                status_code = 502
                yield _sse_error_event(f"Upstream stream interrupted: {exc}")
            except Exception as exc:
                status_code = 500
                yield _sse_error_event(f"Unexpected stream error: {exc}")
            finally:
                latency_ms = int((time.perf_counter() - start) * 1000)
                await record_usage(
                    db,
                    api_key_id=api_key.id,
                    provider=provider.name,
                    model=body.model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    latency_ms=latency_ms,
                    status_code=status_code,
                )

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                # Prevent nginx / reverse proxies from buffering SSE tokens
                "X-Accel-Buffering": "no",
            },
        )

    try:
        response = await handle_chat(body, provider)
        latency_ms = int((time.perf_counter() - start) * 1000)

        usage = response.usage
        await record_usage(
            db,
            api_key_id=api_key.id,
            provider=provider.name,
            model=response.model,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
            total_tokens=usage.total_tokens if usage else 0,
            latency_ms=latency_ms,
            status_code=200,
        )
        return response

    except NotImplementedError as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        await record_usage(
            db,
            api_key_id=api_key.id,
            provider=provider.name,
            model=body.model,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            latency_ms=latency_ms,
            status_code=501,
        )
        raise HTTPException(status_code=501, detail=str(exc))

    except httpx.HTTPStatusError as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        await record_usage(
            db,
            api_key_id=api_key.id,
            provider=provider.name,
            model=body.model,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            latency_ms=latency_ms,
            status_code=exc.response.status_code,
        )
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        )

    except httpx.RequestError as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        await record_usage(
            db,
            api_key_id=api_key.id,
            provider=provider.name,
            model=body.model,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            latency_ms=latency_ms,
            status_code=503,
        )
        raise HTTPException(
            status_code=503,
            detail=f"Provider unreachable: {exc}",
        )
