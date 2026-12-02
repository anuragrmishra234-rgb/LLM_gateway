"""
Health check endpoint.
This is the FIRST thing a load balancer or Kubernetes liveness probe calls.
Keeping it dependency-free (no DB, no Redis) means it always responds,
even when the rest of the system is degraded.
"""
from fastapi import APIRouter
from app.config import settings

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Liveness probe")
async def health_check() -> dict:
    """
    Returns 200 OK when the process is alive.
    Later phases will add a /health/ready endpoint that also checks DB + Redis.
    """
    return {
        "status": "ok",
        "version": settings.APP_VERSION,
        "service": settings.APP_NAME,
    }
