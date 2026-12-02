"""
ORM models for Phase 2.

Design decisions worth knowing:

1. WHY store key_hash and NOT the raw key?
   Same reason password hashing exists: if the DB is breached, the attacker
   gets hashes, not working keys. SHA-256 is fast and deterministic — we can
   hash the incoming key on each request and compare hashes in constant time.

2. WHY store key_prefix?
   Users need a way to identify which key is which without seeing the full key.
   The prefix ("gk-aBcDeFgH...") lets them match a key to a name in the UI
   without storing anything sensitive. Same pattern as GitHub tokens.

3. WHY use String(36) for UUIDs instead of a UUID column type?
   String(36) works identically in PostgreSQL and SQLite. PostgreSQL's native
   UUID type is a minor optimization (4 bytes vs 36 bytes). For a learning
   project it's not worth the portability cost — your tests use SQLite.

4. WHY Float for cost_usd instead of Numeric/Decimal?
   Float has ~15 sig-figs precision, which is more than enough for costs in the
   range of $0.000001–$1.00. Numeric would be more "correct" for money but adds
   complexity for no practical benefit at this scale. Note this in interviews
   as a known trade-off.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class APIKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # SHA-256 hex digest (64 chars). Indexed for fast lookup on every request.
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    # First 12 chars of raw key — safe to show, never enough to brute-force
    key_prefix: Mapped[str] = mapped_column(String(20), nullable=False)
    owner: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    logs: Mapped[list["UsageLog"]] = relationship("UsageLog", back_populates="api_key")

    __table_args__ = (
        Index("ix_api_keys_key_hash", "key_hash"),
    )


class UsageLog(Base):
    __tablename__ = "usage_logs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    api_key_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("api_keys.id"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Phase 9 uses this for cost-by-user/model Grafana panels
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    api_key: Mapped["APIKey"] = relationship("APIKey", back_populates="logs")

    __table_args__ = (
        Index("ix_usage_logs_api_key_id", "api_key_id"),
        Index("ix_usage_logs_created_at", "created_at"),
    )
