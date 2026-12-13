"""Статистика посещений (SPEC §4.10): сырые события, дневные агрегаты, суточные соли.

Ни IP, ни user_id не хранятся. `visitor_hash` — sha256(соль дня + IP + User-Agent):
соль меняется раз в сутки и удаляется, поэтому посетителя нельзя связать между днями.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, Date, DateTime, Index, Integer, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"
    __table_args__ = (Index("ix_analytics_events_type_occurred_at", "type", "occurred_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    type: Mapped[str] = mapped_column(String(16))
    visitor_hash: Mapped[str] = mapped_column(String(32))
    path: Mapped[str | None] = mapped_column(String(200))
    page_type: Mapped[str | None] = mapped_column(String(32))
    entity_slug: Mapped[str | None] = mapped_column(String(100))
    locale: Mapped[str | None] = mapped_column(String(2))
    referrer_host: Mapped[str | None] = mapped_column(String(100))
    utm_source: Mapped[str | None] = mapped_column(String(100))
    utm_medium: Mapped[str | None] = mapped_column(String(100))
    utm_campaign: Mapped[str | None] = mapped_column(String(100))
    device: Mapped[str | None] = mapped_column(String(10))
    browser: Mapped[str | None] = mapped_column(String(20))
    os: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(2))
    props: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


class AnalyticsDaily(Base):
    """Дневной агрегат: metric/dimension/value → count. Строка metric='rollup' — день свёрнут."""

    __tablename__ = "analytics_daily"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    metric: Mapped[str] = mapped_column(String(32), primary_key=True)
    dimension: Mapped[str] = mapped_column(String(32), primary_key=True)
    value: Mapped[str] = mapped_column(String(200), primary_key=True)
    count: Mapped[int] = mapped_column(Integer)


class AnalyticsSalt(Base):
    __tablename__ = "analytics_salts"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    salt: Mapped[bytes] = mapped_column(LargeBinary(32))
