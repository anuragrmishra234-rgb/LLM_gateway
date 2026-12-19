"""
Application entry point.
FastAPI app is created here and all routers are registered.
Keep this file thin — logic belongs in routers and services.
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.api.health import router as health_router
from app.api.chat import router as chat_router
from app.api.keys import router as keys_router
from app.config import settings
from app.db.session import engine
from app.services.gateway import close_provider


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Modern FastAPI lifespan handler (replaces deprecated @app.on_event).
    Code before `yield` runs on startup; code after runs on shutdown.
    """
    # ── startup ──────────────────────────────────────────────────────────────
    yield
    # ── shutdown ─────────────────────────────────────────────────────────────
    await close_provider()   # close the httpx connection pool
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "A production-grade LLM Gateway that sits between client apps "
        "and multiple LLM providers (OpenAI, Anthropic, Google Gemini)."
    ),
    lifespan=lifespan,
    # Disable docs in production — set DEBUG=false
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
)

# ── Routers ──────────────────────────────────────────────────────────────────
# Each phase adds its own router here.
app.include_router(health_router)
app.include_router(chat_router)   # Phase 1: /v1/chat/completions
app.include_router(keys_router)   # Phase 2: /admin/keys, /admin/usage
