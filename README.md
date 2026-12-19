# LLM Gateway

> An OpenAI-compatible API gateway built with FastAPI, async PostgreSQL, and `httpx`.

[![CI](https://github.com/anuragrmishra234-rgb/LLM_gateway/actions/workflows/ci.yml/badge.svg)](https://github.com/anuragrmishra234-rgb/LLM_gateway/actions/workflows/ci.yml)

---

## Completed Phases

| Phase | Name | Summary |
|-------|------|---------|
| 0 | Setup & Scaffolding | Project layout, `pydantic-settings` config, `/health`, Docker Compose, GitHub Actions CI |
| 1 | Basic Forwarding | OpenAI-compatible `POST /v1/chat/completions`, `BaseProvider` interface, `OpenAIProvider` |
| 2 | Auth & Usage Logging | SHA-256 hashed API keys (`gk-...`), `/admin/keys`, `/admin/usage`, Alembic migrations, Postgres `usage_logs` |
| 3 | Streaming (SSE) | `text/event-stream` token streaming, `X-Accel-Buffering: no`, mid-stream error recovery & logging |

---

## Quick Start

```bash
git clone https://github.com/anuragrmishra234-rgb/LLM_gateway.git
cd LLM_gateway

python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env
# Edit .env with your API keys and GATEWAY_MASTER_KEY

docker compose up --build -d
docker compose exec api alembic upgrade head   # create the tables
```

> Run `alembic` inside the `api` container as shown: `.env` points `DATABASE_URL` at the host
> `postgres`, which only exists on the Docker network. To run it from your own machine instead,
> use `localhost` in place of `postgres` in `DATABASE_URL`.

Run tests (no Docker or API keys needed):

```bash
pytest tests/ -v
```

---

## Usage

```bash
# 1. Create a gateway API key
curl -s -X POST http://localhost:8000/admin/keys \
  -H "Content-Type: application/json" \
  -H "X-Master-Key: change-me-before-production" \
  -d '{"name": "demo-app", "owner": "anurag"}'

# 2. Chat completion
curl -s -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer gk-YOUR_KEY_HERE" \
  -d '{"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "Hello!"}]}'

# 3. Streaming completion
curl -N -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer gk-YOUR_KEY_HERE" \
  -d '{"model": "gpt-4o-mini", "stream": true, "messages": [{"role": "user", "content": "Count to 5"}]}'
```
