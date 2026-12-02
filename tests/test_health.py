"""
Phase 0 tests — health endpoint.

Key ideas:
- We use httpx.AsyncClient with ASGITransport so tests run ENTIRELY IN-PROCESS.
  No network, no Docker, no cost. This pattern carries through every phase.
- pytest-asyncio (asyncio_mode = "auto" in pyproject.toml) makes async tests work.
"""
import pytest
from httpx import AsyncClient, ASGITransport

from app.main import app


@pytest.mark.asyncio
async def test_health_returns_200():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_health_response_shape():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/health")

    body = response.json()
    assert body["status"] == "ok"
    assert "version" in body
    assert "service" in body


@pytest.mark.asyncio
async def test_health_unknown_route_returns_404():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/nonexistent")

    assert response.status_code == 404
