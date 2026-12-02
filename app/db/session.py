"""
Async SQLAlchemy engine and session factory.

Key concepts:
- `create_async_engine`: creates a connection pool to Postgres using asyncpg.
  The pool is lazy — no actual connections are made until the first query.
- `async_sessionmaker`: a factory that creates AsyncSession objects.
  Each session is a unit of work: begin → queries → commit/rollback → close.
- `get_db`: FastAPI dependency that yields ONE session per request.
  FastAPI caches dependencies within a request, so every route handler and
  middleware that depends on `get_db` shares the SAME session.

Why async?
- LLM calls take 500ms–30s. While we wait for the LLM, we should be handling
  other requests, not blocking a thread. async/await lets one Python thread
  handle thousands of concurrent requests.
- asyncpg (not psycopg2) is used because it's fully async from the ground up.
"""
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,   # log every SQL query in debug mode
    pool_pre_ping=True,    # test connection health before using from pool
    pool_size=10,          # max connections kept open
    max_overflow=20,       # max extra connections above pool_size
)

# `expire_on_commit=False`: after commit, don't expire attributes.
# Without this, accessing model attributes after commit would trigger a lazy
# SELECT — which is confusing in async code where lazy loads are forbidden.
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncSession:  # type: ignore[return]
    """
    FastAPI dependency — yields an AsyncSession, then closes it.
    Usage: db: AsyncSession = Depends(get_db)
    """
    async with AsyncSessionLocal() as session:
        yield session
