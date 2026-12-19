"""
Phase 1 + Phase 2 tests — /v1/chat/completions endpoint.

Every test injects FakeProvider + in-memory SQLite DB via FastAPI's
dependency_overrides:
- No real network calls
- No Docker required
- Zero cost
"""
import httpx
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.schemas.chat import ChatRequest, ChatResponse

VALID_PAYLOAD = {
    "model": "gpt-4o-mini",
    "messages": [{"role": "user", "content": "Hello, gateway!"}],
}


async def _post(payload: dict, headers: dict | None = None) -> httpx.Response:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        return await client.post("/v1/chat/completions", json=payload, headers=headers)


async def test_chat_requires_auth(db_session, override_provider):
    """Requests without an Authorization header must be rejected with 401."""
    response = await _post(VALID_PAYLOAD)
    assert response.status_code == 401


async def test_chat_returns_200(db_session, override_provider, auth_headers):
    response = await _post(VALID_PAYLOAD, headers=auth_headers)
    assert response.status_code == 200


async def test_chat_response_has_correct_shape(db_session, override_provider, auth_headers):
    response = await _post(VALID_PAYLOAD, headers=auth_headers)
    body = response.json()

    assert body["object"] == "chat.completion"
    assert isinstance(body["id"], str)
    assert isinstance(body["created"], int)
    assert isinstance(body["model"], str)
    assert len(body["choices"]) >= 1
    assert body["choices"][0]["message"]["role"] == "assistant"
    assert isinstance(body["choices"][0]["message"]["content"], str)
    assert "usage" in body


async def test_chat_missing_messages_returns_422(db_session, auth_headers):
    response = await _post({"model": "gpt-4o-mini"}, headers=auth_headers)
    assert response.status_code == 422


async def test_chat_missing_model_returns_422(db_session, auth_headers):
    response = await _post(
        {"messages": [{"role": "user", "content": "hi"}]},
        headers=auth_headers,
    )
    assert response.status_code == 422


async def test_chat_provider_rate_limited_relays_429(
    db_session, fake_provider, override_provider, auth_headers
):
    fake_provider._raises = httpx.HTTPStatusError(
        "rate limited",
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
        response=httpx.Response(429, json={"error": "rate limited"}),
    )
    response = await _post(VALID_PAYLOAD, headers=auth_headers)
    assert response.status_code == 429


async def test_chat_provider_server_error_relays_503(
    db_session, fake_provider, override_provider, auth_headers
):
    fake_provider._raises = httpx.HTTPStatusError(
        "unavailable",
        request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
        response=httpx.Response(503, json={"error": "unavailable"}),
    )
    response = await _post(VALID_PAYLOAD, headers=auth_headers)
    assert response.status_code == 503


async def test_chat_network_error_returns_503(
    db_session, fake_provider, override_provider, auth_headers
):
    fake_provider._raises = httpx.ConnectError("connection refused")
    response = await _post(VALID_PAYLOAD, headers=auth_headers)

    assert response.status_code == 503
    assert "unreachable" in response.json()["detail"].lower()


async def test_chat_streaming_returns_event_stream(
    db_session, override_provider, auth_headers
):
    """Streaming is now implemented in Phase 3 and returns text/event-stream."""
    payload = {**VALID_PAYLOAD, "stream": True}
    response = await _post(payload, headers=auth_headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")


async def test_chat_accepts_multimodal_content_list(
    db_session, override_provider, auth_headers
):
    payload = {
        "model": "gpt-4o-mini",
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": "What is in this image?"},
                {"type": "image_url", "image_url": {"url": "https://example.com/a.png"}},
            ],
        }],
    }
    response = await _post(payload, headers=auth_headers)
    assert response.status_code == 200


async def test_chat_keeps_tool_calls_in_response(
    db_session, fake_provider, override_provider, auth_headers
):
    """Fields the schema does not list (tool_calls) must reach the client."""
    tool_calls = [{
        "id": "call_1",
        "type": "function",
        "function": {"name": "get_weather", "arguments": '{"city": "Pune"}'},
    }]
    fake_provider._response = ChatResponse(
        id="chatcmpl-1",
        created=0,
        model="gpt-4o-mini",
        choices=[{
            "index": 0,
            "message": {"role": "assistant", "content": None, "tool_calls": tool_calls},
            "finish_reason": "tool_calls",
        }],
    )
    response = await _post(VALID_PAYLOAD, headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["tool_calls"] == tool_calls


def test_tool_messages_keep_their_fields_when_forwarded():
    """What the provider sends upstream must still carry tool fields."""
    request = ChatRequest(
        model="gpt-4o-mini",
        messages=[
            {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1"}]},
            {"role": "tool", "tool_call_id": "call_1", "content": "31C"},
        ],
    )
    dumped = request.model_dump(exclude_none=True)
    assert dumped["messages"][0]["tool_calls"] == [{"id": "call_1"}]
    assert dumped["messages"][1]["tool_call_id"] == "call_1"
