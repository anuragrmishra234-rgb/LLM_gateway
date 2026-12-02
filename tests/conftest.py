"""
Shared pytest fixtures for the whole test suite.

conftest.py is auto-loaded by pytest — no import needed in test files.

Phase 2 additions:
- `db_session`: creates a fresh in-memory SQLite async database per test,
  runs `Base.metadata.create_all`, overrides `get_db`, and tears down cleanly.
  Zero Docker required, <10ms per test!
- `created_api_key` & `auth_headers`: issues a real APIKey row in the test DB
  and returns `{"Authorization": "Bearer gk-..."}`.
"""
import json
from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.security import generate_api_key
from app.db.base import Base
from app.db.models import APIKey
from app.db.session import get_db
from app.main import app
from app.providers.base import BaseProvider
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.gateway import get_provider


class FakeProvider(BaseProvider):
    """
    A fully in-process fake provider.
    - No network calls
    - No API key needed
    - Configurable: change `response`, `raises`, `stream_chunks`, or `stream_raises`
    """
    name = "fake"

    def __init__(
        self,
        response: ChatResponse | None = None,
        raises: Exception | None = None,
        stream_chunks: list[str] | None = None,
        stream_raises_after: int | None = None,
        stream_raises: Exception | None = None,
    ) -> None:
        self._response = response or ChatResponse.make_mock()
        self._raises = raises
        self._stream_chunks = stream_chunks or [
            f'data: {json.dumps({"id": "chatcmpl-1", "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"role": "assistant", "content": "Hello"}, "finish_reason": None}]})}\n\n',
            f'data: {json.dumps({"id": "chatcmpl-1", "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": " world!"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})}\n\n',
            "data: [DONE]\n\n",
        ]
        self._stream_raises_after = stream_raises_after
        self._stream_raises = stream_raises

    async def chat(self, request: ChatRequest) -> ChatResponse:
        if self._raises is not None:
            raise self._raises
        return self._response

    async def chat_stream(self, request: ChatRequest) -> AsyncIterator[str]:
        if self._raises is not None:
            raise self._raises
        for idx, chunk in enumerate(self._stream_chunks):
            if (
                self._stream_raises is not None
                and self._stream_raises_after is not None
                and idx >= self._stream_raises_after
            ):
                raise self._stream_raises
            yield chunk


@pytest.fixture
def fake_provider() -> FakeProvider:
    """Returns a default FakeProvider that returns a successful response."""
    return FakeProvider()


@pytest.fixture(autouse=False)
def override_provider(fake_provider: FakeProvider):
    """Override the real OpenAI provider with FakeProvider for a test."""
    app.dependency_overrides[get_provider] = lambda: fake_provider
    yield
    app.dependency_overrides.pop(get_provider, None)


@pytest.fixture(autouse=False)
async def db_session():
    """
    Create an isolated in-memory SQLite database for a single test,
    override FastAPI's `get_db`, and drop everything on teardown.
    """
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db

    async with session_factory() as session:
        yield session

    app.dependency_overrides.pop(get_db, None)
    await engine.dispose()


@pytest.fixture
async def created_api_key(db_session: AsyncSession) -> tuple[APIKey, str]:
    """Insert an active API key into the test DB and return (APIKey, raw_key)."""
    raw_key, key_hash, key_prefix = generate_api_key()
    api_key = APIKey(
        name="test-key",
        owner="test-user",
        key_hash=key_hash,
        key_prefix=key_prefix,
    )
    db_session.add(api_key)
    await db_session.commit()
    await db_session.refresh(api_key)
    return api_key, raw_key


@pytest.fixture
def auth_headers(created_api_key: tuple[APIKey, str]) -> dict[str, str]:
    """Authorization header dict ready to pass to AsyncClient."""
    _, raw_key = created_api_key
    return {"Authorization": f"Bearer {raw_key}"}
