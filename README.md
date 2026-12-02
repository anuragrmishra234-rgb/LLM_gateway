# LLM Gateway

> A production-grade API gateway that sits between client apps and multiple LLM providers (OpenAI, Anthropic, Google Gemini).  
> Built as a portfolio project to demonstrate real-world backend engineering skills.

[![CI](https://github.com/YOUR_USERNAME/llm-gateway/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/llm-gateway/actions/workflows/ci.yml)

---

## Quick start

```bash
# 1. Clone and enter the repo
git clone https://github.com/YOUR_USERNAME/llm-gateway
cd llm-gateway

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

# 6. Check it's alive
curl http://localhost:8000/health
```

---

## Architecture

> Architecture diagram will be added in Phase 12.

---

## Phases

| Phase | Name | Status |
|-------|------|--------|
| 0 | Setup & Scaffolding | ✅ Done |
| 1 | Basic Forwarding | 🔜 |
| 2 | Auth & Usage Logging | 🔜 |
| 3 | Streaming | 🔜 |
| 4 | Multiple Providers | 🔜 |
| 5 | Reliability | 🔜 |
| 6 | Rate Limiting & Budgets | 🔜 |
| 7 | Caching | 🔜 |
| 8 | Smart Routing | 🔜 |
| 9 | Observability | 🔜 |
| 10 | Hardening & Proof | 🔜 |
| 11 | PII Redactor | 🔜 |
| 12 | Polish & Ship | 🔜 |

---

## Design decisions & trade-offs

> Will be filled in as each phase is completed.
