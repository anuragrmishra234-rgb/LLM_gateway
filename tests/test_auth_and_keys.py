"""
Phase 2 tests — API key management, authentication, and usage logging.
"""
import httpx
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import APIKey, UsageLog
from app.main import app

MASTER_HEADERS = {"X-Master-Key": settings.GATEWAY_MASTER_KEY}

VALID_CHAT_PAYLOAD = {
    "model": "gpt-4o-mini",
    "messages": [{"role": "user", "content": "Hello!"}],
}


async def test_create_key_requires_master_key(db_session):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        res = await client.post("/admin/keys", json={"name": "my-app"})
    assert res.status_code == 403


async def test_create_key_stores_hash_not_raw_key(db_session: AsyncSession):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        res = await client.post(
            "/admin/keys",
            json={"name": "prod-app", "owner": "anurag"},
            headers=MASTER_HEADERS,
        )

    assert res.status_code == 201
    body = res.json()
    raw_key = body["key"]
    assert raw_key.startswith("gk-")
    assert body["key_prefix"] == raw_key[:12]

    # Verify DB stores the SHA-256 hash, never the raw key
    row = (await db_session.execute(select(APIKey).where(APIKey.id == body["id"]))).scalar_one()
    assert row.key_hash != raw_key
    assert len(row.key_hash) == 64


async def test_list_keys_hides_raw_key_and_hash(db_session, created_api_key):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        res = await client.get("/admin/keys", headers=MASTER_HEADERS)

    assert res.status_code == 200
    items = res.json()
    assert len(items) == 1
    assert "key" not in items[0]
    assert "key_hash" not in items[0]
    assert items[0]["key_prefix"].startswith("gk-")


async def test_invalid_bearer_key_returns_401(db_session, override_provider):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        res = await client.post(
            "/v1/chat/completions",
            json=VALID_CHAT_PAYLOAD,
            headers={"Authorization": "Bearer gk-totally-fake-key"},
        )
    assert res.status_code == 401


async def test_revoked_key_returns_401(db_session, override_provider, created_api_key):
    api_key, raw_key = created_api_key

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        # Revoke the key
        del_res = await client.delete(f"/admin/keys/{api_key.id}", headers=MASTER_HEADERS)
        assert del_res.status_code == 204

        # Now try to use it
        chat_res = await client.post(
            "/v1/chat/completions",
            json=VALID_CHAT_PAYLOAD,
            headers={"Authorization": f"Bearer {raw_key}"},
        )
    assert chat_res.status_code == 401


async def test_chat_logs_usage_on_success(
    db_session: AsyncSession, override_provider, created_api_key
):
    api_key, raw_key = created_api_key

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        res = await client.post(
            "/v1/chat/completions",
            json=VALID_CHAT_PAYLOAD,
            headers={"Authorization": f"Bearer {raw_key}"},
        )
    assert res.status_code == 200

    logs = (await db_session.execute(select(UsageLog))).scalars().all()
    assert len(logs) == 1
    log = logs[0]
    assert log.api_key_id == api_key.id
    assert log.provider == "fake"
    assert log.model == "gpt-4o-mini"
    assert log.prompt_tokens == 10
    assert log.completion_tokens == 8
    assert log.total_tokens == 18
    assert log.cost_usd > 0
    assert log.latency_ms >= 0
    assert log.status_code == 200


async def test_chat_logs_usage_on_provider_error(
    db_session: AsyncSession, fake_provider, override_provider, created_api_key
):
    api_key, raw_key = created_api_key
    fake_provider._raises = httpx.ConnectError("upstream down")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        res = await client.post(
            "/v1/chat/completions",
            json=VALID_CHAT_PAYLOAD,
            headers={"Authorization": f"Bearer {raw_key}"},
        )
    assert res.status_code == 503

    logs = (await db_session.execute(select(UsageLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].status_code == 503
    assert logs[0].total_tokens == 0
    assert logs[0].cost_usd == 0.0


async def test_admin_usage_endpoint_returns_logs(
    db_session, override_provider, auth_headers
):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        await client.post(
            "/v1/chat/completions",
            json=VALID_CHAT_PAYLOAD,
            headers=auth_headers,
        )
        usage_res = await client.get("/admin/usage", headers=MASTER_HEADERS)

    assert usage_res.status_code == 200
    rows = usage_res.json()
    assert len(rows) == 1
    assert rows[0]["status_code"] == 200
