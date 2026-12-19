"""
Phase 3 tests — Server-Sent Events (SSE) streaming and mid-stream error handling.
"""
import json

import httpx
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UsageLog
from app.main import app

STREAM_PAYLOAD = {
    "model": "gpt-4o-mini",
    "messages": [{"role": "user", "content": "Stream hello"}],
    "stream": True,
}


async def test_stream_requires_auth(db_session, override_provider):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        res = await client.post("/v1/chat/completions", json=STREAM_PAYLOAD)
    assert res.status_code == 401


async def test_stream_returns_sse_chunks_and_done(
    db_session: AsyncSession, override_provider, auth_headers
):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        async with client.stream(
            "POST", "/v1/chat/completions", json=STREAM_PAYLOAD, headers=auth_headers
        ) as res:
            assert res.status_code == 200
            assert res.headers["content-type"].startswith("text/event-stream")
            assert res.headers.get("x-accel-buffering") == "no"
            body = (await res.aread()).decode("utf-8")

    lines = [line for line in body.splitlines() if line.startswith("data: ")]
    assert len(lines) == 3
    assert "Hello" in lines[0]
    assert " world!" in lines[1]
    assert lines[2] == "data: [DONE]"

    # Verify usage was logged with tokens from the final chunk
    logs = (await db_session.execute(select(UsageLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].status_code == 200
    assert logs[0].total_tokens == 15


async def test_stream_midstream_disconnect_emits_error_event_and_logs_502(
    db_session: AsyncSession, fake_provider, override_provider, auth_headers
):
    """
    Simulate the upstream LLM dying after sending 1 token.
    The gateway must NOT crash — it must emit a clean SSE error event,
    terminate with [DONE], and log status_code=502 in usage_logs.
    """
    fake_provider._stream_raises_after = 1
    fake_provider._stream_raises = httpx.ReadError("connection reset by peer")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        async with client.stream(
            "POST", "/v1/chat/completions", json=STREAM_PAYLOAD, headers=auth_headers
        ) as res:
            assert res.status_code == 200
            body = (await res.aread()).decode("utf-8")

    lines = [line for line in body.splitlines() if line.startswith("data: ")]
    # First chunk arrived, then error event, then [DONE]
    assert len(lines) == 3
    assert "Hello" in lines[0]
    err_payload = json.loads(lines[1].removeprefix("data: "))
    assert err_payload["error"]["type"] == "stream_error"
    assert "interrupted" in err_payload["error"]["message"].lower()
    assert lines[2] == "data: [DONE]"

    logs = (await db_session.execute(select(UsageLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].status_code == 502


# ── Usage-only chunk (OpenAI `stream_options.include_usage`) ──────────────────
# The provider always asks upstream for usage. OpenAI then sends one extra
# chunk with `choices: []` and the token counts, just before [DONE].

def _usage_only_stream() -> list[str]:
    return [
        f'data: {json.dumps({"id": "c1", "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": "Hi"}, "finish_reason": "stop"}]})}\n\n',
        f'data: {json.dumps({"id": "c1", "object": "chat.completion.chunk", "choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}})}\n\n',
        "data: [DONE]\n\n",
    ]


async def _stream_body(payload: dict, headers: dict) -> str:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        async with client.stream(
            "POST", "/v1/chat/completions", json=payload, headers=headers
        ) as res:
            assert res.status_code == 200
            return (await res.aread()).decode("utf-8")


async def test_stream_hides_usage_chunk_but_logs_tokens(
    db_session: AsyncSession, fake_provider, override_provider, auth_headers
):
    """Client did not ask for usage: the chunk is hidden, but still logged."""
    fake_provider._stream_chunks = _usage_only_stream()
    body = await _stream_body(STREAM_PAYLOAD, auth_headers)

    lines = [line for line in body.splitlines() if line.startswith("data: ")]
    assert len(lines) == 2
    assert '"usage"' not in body

    logs = (await db_session.execute(select(UsageLog))).scalars().all()
    assert logs[0].prompt_tokens == 7
    assert logs[0].total_tokens == 10
    assert logs[0].cost_usd > 0


async def test_stream_forwards_usage_chunk_when_client_asks(
    db_session: AsyncSession, fake_provider, override_provider, auth_headers
):
    fake_provider._stream_chunks = _usage_only_stream()
    payload = {**STREAM_PAYLOAD, "stream_options": {"include_usage": True}}
    body = await _stream_body(payload, auth_headers)

    lines = [line for line in body.splitlines() if line.startswith("data: ")]
    assert len(lines) == 3
    assert '"usage"' in lines[1]
