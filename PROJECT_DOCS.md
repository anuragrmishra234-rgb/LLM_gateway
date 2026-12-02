# LLM Gateway — Complete Technical Documentation

This document explains **every technology** used across the LLM Gateway, **why** it is used, a **concrete example**, the **end-to-end request flow diagram**, and a **phase-by-phase breakdown (Phases 0–12)**.

---

## 1. Technology Stack & Concrete Examples

| Technology | Category | What It Is Used For | Concrete Example in This Project |
| :--- | :--- | :--- | :--- |
| **Python 3.12+** | Language | Core backend language; strong async ecosystem (`asyncio`) for I/O-bound LLM proxy workloads. | `async def handle_chat(...)` handles thousands of concurrent waiting LLM connections on a single event loop. |
| **FastAPI** | Web Framework | Exposes OpenAI-compatible HTTP endpoints (`/v1/chat/completions`), admin routes (`/admin/keys`), automatic OpenAPI docs, and Dependency Injection. | `api_key: APIKey = Depends(get_current_api_key)` validates Bearer tokens before any route handler runs. |
| **Pydantic v2 & pydantic-settings** | Validation & Config | Validates incoming JSON schemas (`ChatRequest`) and loads `.env` / environment variables into a typed `Settings` object. | `ChatRequest` uses `extra="allow"` so unknown OpenAI fields like `seed` pass through untouched. |
| **httpx (AsyncClient)** | Async HTTP Client | Makes non-blocking HTTP & streaming SSE calls to upstream LLM providers while reusing a persistent TCP/TLS connection pool. | `async with self._client.stream("POST", "/v1/chat/completions", ...)` streams tokens as they arrive. |
| **PostgreSQL 16 + pgvector** | Primary Database & Vector Store | Stores durable relational data (`api_keys`, `usage_logs`) and vector embeddings for semantic prompt caching (Phase 7). | `usage_logs` records `prompt_tokens`, `completion_tokens`, `cost_usd`, and `latency_ms` per request. |
| **SQLAlchemy 2.0 (Async)** | ORM | Type-safe async SQL queries and connection pooling (`asyncpg` in prod, `aiosqlite` in tests). | `select(APIKey).where(APIKey.key_hash == key_hash)` looks up hashed keys asynchronously. |
| **Alembic** | DB Migrations | Version-controls database schema changes cleanly across environments. | `alembic upgrade head` applies `0001_initial_auth_and_usage.py` to create tables & indexes. |
| **Redis + Lua Scripts** | In-Memory Store & Rate Limiter | Sub-millisecond sliding-window rate limiting (RPM & TPM) using atomic Lua scripts, exact-match prompt caching, and circuit-breaker state. | A single Lua script checks & increments both request count and token count atomically so concurrent requests cannot race. |
| **Prometheus** | Metrics Collection | Scrapes `/metrics` endpoint for counters, gauges, and latency histograms (RED metrics). | `http_request_duration_seconds` histogram tracks p50/p95/p99 latency per model and provider. |
| **Grafana** | Observability Dashboards | Visualizes Prometheus metrics in real-time panels (cost by user/model, cache hit rate, failover count). | A Grafana panel alerts when provider error rate spikes or circuit breakers open. |
| **Microsoft Presidio** | PII Redaction (Phase 11) | Detects and masks sensitive entities (emails, phone numbers, names, IDs) before prompts leave the gateway, then restores them in the reply. | `"Email john@acme.com"` → `"Email [EMAIL_1]"` sent to OpenAI → restored before returning to client. |
| **Docker & Docker Compose** | Containerization | Packages the FastAPI app (`python:3.12-slim`) alongside Postgres (`pgvector:pg16`) and Redis (`redis:7-alpine`) with health checks. | `docker compose up --build` starts the full stack with one command. |
| **pytest + pytest-asyncio + aiosqlite** | Automated Testing | Runs fast, zero-cost, in-process unit & integration tests using `FakeProvider` and in-memory SQLite. | `pytest tests/ -v` verifies auth, usage logging, streaming, and error relay in ~2 seconds with \$0 API spend. |
| **k6 / Locust** | Load Testing (Phase 10) | Simulates 200+ RPS traffic spikes to benchmark p99 latency, rate-limit accuracy, and failover behavior under load. | A k6 script ramps to 200 VUs while killing the primary mock provider mid-test. |
| **GitHub Actions** | CI/CD | Automatically installs dependencies and runs `pytest` on every push and pull request. | `.github/workflows/ci.yml` blocks merges if any test fails. |

---

## 2. End-to-End Request Flow Diagram

```mermaid
flowchart TD
    Client["Client App / OpenAI SDK"] -->|"POST /v1/chat/completions\n(Authorization: Bearer gk-...)"| FastAPI["FastAPI Gateway"]

    FastAPI --> Auth["Phase 2: Auth Dependency\nSHA-256 hash -> Postgres api_keys"]
    Auth -->|"Invalid / Revoked"| Err401["401 Unauthorized"]
    Auth -->|"Valid Key"| PII["Phase 11: PII Redactor\nMask emails/phones -> placeholders"]

    PII --> RateLimit["Phase 6: Redis + Lua\nCheck RPM, TPM & Monthly Budget"]
    RateLimit -->|"Exceeded"| Err429["429 / 402 Limit Exceeded"]
    RateLimit -->|"Allowed"| Cache["Phase 7: Two-Tier Cache\n1. Redis Exact Match\n2. pgvector Semantic Match"]

    Cache -->|"Cache HIT"| RestorePII["Restore PII & Log Usage (0ms/0 cost)"]
    Cache -->|"Cache MISS"| Router["Phase 8: Smart Router\nCost / Latency / Canary Rules"]

    Router --> Reliability["Phase 5: Reliability Layer\nTimeout + Exponential Backoff + Circuit Breaker"]
    Reliability -->|"Stream = false"| Providers["Phase 4: Provider Adapters\nOpenAI | Anthropic | Gemini"]
    Reliability -->|"Stream = true"| SSE["Phase 3: SSE Stream\nToken-by-token + Mid-stream error handling"]

    Providers -->|"Primary Fails"| Failover["Failover to Backup Provider"]
    Failover --> Providers

    Providers --> StoreCache["Store in Redis + pgvector"]
    StoreCache --> RestorePII
    SSE --> LogUsage["Log Usage, Cost & Latency\nto Postgres usage_logs"]
    RestorePII --> LogUsage

    LogUsage --> Metrics["Phase 9: Prometheus /metrics\n-> Grafana Dashboard"]
    LogUsage --> Client
```

---

## 3. Detailed Phase-by-Phase Breakdown

### Phase 0 — Setup & Scaffolding *(Done)*
- **What it builds:** Project folder structure (`app/`, `tests/`, `.github/workflows/`), `pydantic-settings` config (`app/config.py`), `/health` liveness probe, `Dockerfile`, `docker-compose.yml` (FastAPI + Postgres + Redis), and GitHub Actions CI.
- **Why it matters:** Establishes a clean separation of concerns and a working CI pipeline before any feature code is written.

### Phase 1 — Basic Forwarding *(Done)*
- **What it builds:** OpenAI-compatible `POST /v1/chat/completions` endpoint, `ChatRequest` / `ChatResponse` Pydantic schemas, `BaseProvider` abstract interface (Strategy pattern), `OpenAIProvider` with shared `httpx.AsyncClient` connection pool, and `FakeProvider` for zero-cost testing.
- **Why it matters:** Any app using the official OpenAI SDK can point `base_url` at the gateway without changing client code.

### Phase 2 — Auth & Usage Logging *(Done)*
- **What it builds:** `api_keys` and `usage_logs` tables in Postgres via async SQLAlchemy + Alembic migrations, SHA-256 hashed API keys (`gk-...`), `X-Master-Key` protected `/admin/keys` & `/admin/usage` endpoints, soft key revocation (`is_active=False`), and per-request token/USD cost/latency logging.
- **Why it matters:** Secures the gateway against unauthorized spend and creates an auditable billing/observability trail.

### Phase 3 — Streaming (SSE) *(Done)*
- **What it builds:** Server-Sent Events (`text/event-stream`) streaming via `StreamingResponse`, async generator token-by-token forwarding, and graceful mid-stream error handling (emitting an SSE error event + `[DONE]` and logging partial/failed streams).
- **Why it matters:** Streaming reduces Time-To-First-Token (TTFT) from seconds to milliseconds for chat UIs.

### Phase 4 — Multiple Providers
- **What it builds:** Concrete adapters for Anthropic (`/v1/messages`) and Google Gemini, translating their proprietary request/response formats into the canonical OpenAI schema, selectable via header/model prefix.
- **Why it matters:** Eliminates vendor lock-in; clients talk one API while the gateway speaks many.

### Phase 5 — Reliability
- **What it builds:** Configurable timeouts, retries with exponential backoff + jitter, automatic provider failover, and a state-machine Circuit Breaker (`CLOSED` → `OPEN` → `HALF_OPEN`).
- **Why it matters:** Prevents cascading failures and keeps client apps online even when an upstream LLM provider has an outage.

### Phase 6 — Rate Limiting & Budgets
- **What it builds:** Redis sliding-window rate limiters (Requests/Min and Tokens/Min) using atomic Lua scripts, plus monthly USD spend caps enforced per API key.
- **Why it matters:** Protects against runaway loops, abuse, and surprise cloud AI bills.

### Phase 7 — Caching
- **What it builds:** Exact-match prompt caching in Redis (sub-5ms hits) followed by semantic caching using prompt embeddings stored in PostgreSQL `pgvector` (cosine similarity lookup).
- **Why it matters:** Cuts LLM costs and latency dramatically for repeated or semantically identical queries.

### Phase 8 — Smart Routing
- **What it builds:** Config-driven routing rules (cost-aware routing to cheaper models for simple prompts, latency-aware routing, weighted canary rollouts).
- **Why it matters:** Optimizes the cost-vs-quality trade-off automatically without client changes.

### Phase 9 — Observability
- **What it builds:** Prometheus `/metrics` instrumentation (RED metrics, cost by user/model, cache hit rate, p50/p95/p99 latency histograms, failover counts) and a pre-built Grafana dashboard JSON.
- **Why it matters:** Gives operators real-time visibility into gateway health, spend, and tail latency.

### Phase 10 — Hardening & Proof
- **What it builds:** k6/Locust load tests (200+ RPS), automated failover demo (killing primary provider mid-load), Redis Lua vs. non-Lua race-condition proof, and benchmark tables.
- **Why it matters:** Proves every performance and reliability claim with reproducible numbers.

### Phase 11 — PII Redactor *(Original Feature)*
- **What it builds:** Microsoft Presidio + regex pipeline that detects and masks PII (`[EMAIL_1]`, `[PHONE_1]`, etc.) before prompts reach external LLMs, and re-injects original values in the response.
- **Why it matters:** Enables GDPR/HIPAA-conscious teams to use external LLMs safely without leaking customer data.

### Phase 12 — Polish & Ship
- **What it builds:** Finalized `README.md` with architecture diagrams, design trade-offs, benchmarks, *"Why not just use LiteLLM?"* comparison, free-tier deployment, and a 2-minute demo script.
- **Why it matters:** Turns the codebase into an interview-ready, recruiter-friendly signature portfolio project.
