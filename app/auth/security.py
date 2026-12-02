"""
Cryptographic helpers for gateway API keys and admin master key verification.

Security principles:
1. API keys are generated using `secrets.token_urlsafe(32)` (256 bits of entropy).
2. We ONLY store `SHA-256(raw_key)` in the database — never the raw key.
3. Why SHA-256 instead of bcrypt/argon2?
   - bcrypt/argon2 are intentionally slow (~100ms per check) to defend weak
     human passwords against brute-force.
   - A 256-bit random API key cannot be brute-forced, and adding 100ms of
     bcrypt CPU work to EVERY API request would destroy gateway latency.
   - SHA-256 takes < 1 microsecond and is safe for high-entropy random tokens.
4. Master key comparison uses `secrets.compare_digest` to prevent timing attacks.
"""
import hashlib
import secrets

from fastapi import Header, HTTPException, status

from app.config import settings

KEY_PREFIX_TAG = "gk-"


def hash_api_key(raw_key: str) -> str:
    """Return the lowercase 64-char SHA-256 hex digest of a raw API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """
    Generate a new gateway API key.

    Returns:
        (raw_key, key_hash, key_prefix)
        - raw_key: shown to the user ONCE, never stored
        - key_hash: stored in DB for authentication
        - key_prefix: first 12 chars (e.g. 'gk-a1b2c3d4e') for display
    """
    raw_key = f"{KEY_PREFIX_TAG}{secrets.token_urlsafe(32)}"
    key_hash = hash_api_key(raw_key)
    key_prefix = raw_key[:12]
    return raw_key, key_hash, key_prefix


async def verify_master_key(
    x_master_key: str | None = Header(default=None, alias="X-Master-Key"),
) -> None:
    """
    FastAPI dependency protecting /admin/* endpoints.
    Uses constant-time comparison to avoid timing side-channels.
    """
    if not x_master_key or not secrets.compare_digest(
        x_master_key, settings.GATEWAY_MASTER_KEY
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing X-Master-Key.",
        )
