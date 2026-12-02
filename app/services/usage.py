"""
Usage logging service — writes a UsageLog row for every /v1/chat/completions call.
"""
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UsageLog
from app.services.pricing import calculate_cost_usd


async def record_usage(
    db: AsyncSession,
    *,
    api_key_id: str,
    provider: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    latency_ms: int,
    status_code: int,
) -> UsageLog:
    """Persist a single usage log entry and commit it."""
    cost_usd = calculate_cost_usd(model, prompt_tokens, completion_tokens)
    entry = UsageLog(
        api_key_id=api_key_id,
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
        status_code=status_code,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return entry
