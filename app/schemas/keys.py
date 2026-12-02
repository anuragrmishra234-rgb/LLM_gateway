"""
Pydantic schemas for API key management and usage log queries.
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class CreateKeyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, examples=["my-app-dev"])
    owner: Optional[str] = Field(default=None, max_length=255, examples=["alice@example.com"])


class CreateKeyResponse(BaseModel):
    id: str
    name: str
    # Returned ONLY at creation time — cannot be retrieved again.
    key: str
    key_prefix: str
    owner: Optional[str] = None
    created_at: datetime


class KeyInfoResponse(BaseModel):
    id: str
    name: str
    key_prefix: str
    owner: Optional[str] = None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UsageLogResponse(BaseModel):
    id: str
    api_key_id: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    latency_ms: int
    status_code: int
    created_at: datetime

    model_config = {"from_attributes": True}
