# LLM Gateway

> A production-grade API gateway that sits between client apps and multiple LLM providers (OpenAI, Anthropic, Google Gemini).  
> Built as a portfolio project to demonstrate real-world backend engineering skills.

[![CI](https://github.com/anuragrmishra234-rgb/LLM_gateway/actions/workflows/ci.yml/badge.svg)](https://github.com/anuragrmishra234-rgb/LLM_gateway/actions/workflows/ci.yml)

📖 **Full Technical Docs & Flow Diagram:** [PROJECT_DOCS.md](./PROJECT_DOCS.md)

---

## Quick start

```bash
# 1. Clone and enter the repo
git clone https://github.com/anuragrmishra234-rgb/LLM_gateway.git
cd LLM_gateway

# 2. Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements-dev.txt

# 4. Configure environment
cp .env.example .env
# Edit .env and fill in your secrets

# 5. Start infrastructure + gateway
docker compose up --build

# 6. Run database migrations (in a new terminal)
alembic upgrade head

# 7. Check it's alive
curl http://localhost:8000/health
```

### Run the test suite (zero cost, no Docker required)

```bash
pytest tests/ -v
```

---

## Usage (Phases 1–3)

```bash
# 1. Issue a gateway API key (requires X-Master-Key from .env)
curl -s -X POST http://localhost:8000/admin/keys \
  -H "Content-Type: application/json" \
  -H "X-Master-Key: change-me-before-production" \
  -d '{"name": "demo-app", "owner": "anurag"}'

# 2. Standard completion
curl -s -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer gk-YOUR_KEY_HERE" \
  -d '{"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "Hello!"}]}'

# 3. Streaming completion (SSE)
curl -N -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer gk-YOUR_KEY_HERE" \
  -d '{"model": "gpt-4o-mini", "stream": true, "messages": [{"role": "user", "content": "Count to 5"}]}'

# 4. Query usage, tokens, cost, and latency logs
curl -s http://localhost:8000/admin/usage \
  -H "X-Master-Key: change-me-before-production"
```

---

## Architecture

See the full end-to-end Mermaid request flow diagram and technology breakdown in [PROJECT_DOCS.md](./PROJECT_DOCS.md).

---

## Phases

| Phase | Name | Status |
|-------|------|--------|
| 0 | Setup & Scaffolding | ✅ Done |
| 1 | Basic Forwarding (`/v1/chat/completions`) | ✅ Done |
| 2 | Auth & Usage Logging (SHA-256 keys + Postgres) | ✅ Done |
| 3 | Streaming (SSE + mid-stream error recovery) | ✅ Done |
| 4 | Multiple Providers | 🔜 Next |
| 5 | Reliability | 🔜 |
| 6 | Rate Limiting & Budgets | 🔜 |
| 7 | Caching | 🔜 |
| 8 | Smart Routing | 🔜 |
| 9 | Observability | 🔜 |
| 10 | Hardening & Proof | 🔜 |
| 11 | PII Redactor | 🔜 |
| 12 | Polish & Ship | 🔜 |

---

## Design decisions & trade-offs (so far)

- **OpenAI-compatible `/v1/chat/completions` (`extra="allow"`):** Any OpenAI SDK client works by changing `base_url`; unknown request fields pass through untouched.
- **FastAPI `dependency_overrides` + `FakeProvider` + in-memory `aiosqlite`:** Tests run in-process in ~2s with zero Docker dependencies and \$0 API cost.
- **SHA-256 for API key hashing (instead of bcrypt):** 256-bit random tokens cannot be brute-forced, and SHA-256 avoids adding ~100ms of CPU overhead per API request.
- **Soft key revocation (`is_active = False`):** Preserves foreign-key integrity with `usage_logs` for historical billing/audit trails.
- **SSE mid-stream error recovery:** Once `200 text/event-stream` headers are sent, HTTP status cannot be changed; upstream disconnects emit a structured `stream_error` SSE event + `[DONE]` and log `502` in `usage_logs`.
