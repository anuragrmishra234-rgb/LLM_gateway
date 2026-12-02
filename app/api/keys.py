"""
Admin endpoints for managing gateway API keys and viewing usage logs.
All routes here require `X-Master-Key: <GATEWAY_MASTER_KEY>`.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import generate_api_key, verify_master_key
from app.db.models import APIKey, UsageLog
from app.db.session import get_db
from app.schemas.keys import (
    CreateKeyRequest,
    CreateKeyResponse,
    KeyInfoResponse,
    UsageLogResponse,
)

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(verify_master_key)],
)


@router.post(
    "/keys",
    response_model=CreateKeyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Issue a new gateway API key",
)
async def create_key(
    body: CreateKeyRequest,
    db: AsyncSession = Depends(get_db),
) -> CreateKeyResponse:
    """
    Creates a new API key. The raw key is returned ONCE in this response
    and never stored — only its SHA-256 hash is saved to the database.
    """
    raw_key, key_hash, key_prefix = generate_api_key()
    api_key = APIKey(
        name=body.name,
        owner=body.owner,
        key_hash=key_hash,
        key_prefix=key_prefix,
    )
    db.add(api_key)
    await db.commit()
    await db.refresh(api_key)

    return CreateKeyResponse(
        id=api_key.id,
        name=api_key.name,
        key=raw_key,
        key_prefix=api_key.key_prefix,
        owner=api_key.owner,
        created_at=api_key.created_at,
    )


@router.get(
    "/keys",
    response_model=list[KeyInfoResponse],
    summary="List all API keys (prefixes only)",
)
async def list_keys(
    db: AsyncSession = Depends(get_db),
) -> list[KeyInfoResponse]:
    result = await db.execute(select(APIKey).order_by(APIKey.created_at.desc()))
    keys = result.scalars().all()
    return [KeyInfoResponse.model_validate(k) for k in keys]


@router.delete(
    "/keys/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke an API key",
)
async def revoke_key(
    key_id: str,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Soft-revoke a key (`is_active = False`) so historical usage_logs stay intact."""
    result = await db.execute(select(APIKey).where(APIKey.id == key_id))
    api_key = result.scalar_one_or_none()
    if api_key is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"API key {key_id!r} not found.",
        )
    api_key.is_active = False
    await db.commit()


@router.get(
    "/usage",
    response_model=list[UsageLogResponse],
    summary="Query recent usage logs",
)
async def list_usage(
    api_key_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[UsageLogResponse]:
    stmt = select(UsageLog).order_by(UsageLog.created_at.desc()).limit(limit)
    if api_key_id is not None:
        stmt = stmt.where(UsageLog.api_key_id == api_key_id)
    result = await db.execute(stmt)
    logs = result.scalars().all()
    return [UsageLogResponse.model_validate(log) for log in logs]
