"""SQLAlchemy ORM models — mirror of docs/canteen-demand-forecasting.md §4."""

from __future__ import annotations

import enum
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.db import Base


def _json_type() -> JSON:
    """JSON on SQLite, JSONB on PostgreSQL."""
    return JSON().with_variant(JSONB(), "postgresql")


class UserRole(str, enum.Enum):
    staff = "staff"
    manager = "manager"
    admin = "admin"


class SalesSource(str, enum.Enum):
    form = "form"
    csv = "csv"


class EventType(str, enum.Enum):
    holiday = "holiday"
    festival = "festival"
    exam = "exam"
    sports = "sports"
    weather = "weather"
    other = "other"


class BatchStatus(str, enum.Enum):
    processing = "processing"
    completed = "completed"
    failed = "failed"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, name="user_role"), nullable=False, default=UserRole.staff
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MenuItem(Base):
    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False, default="plate")
    shelf_life_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    sales: Mapped[list[DailySale]] = relationship(back_populates="item")
    forecasts: Mapped[list[Forecast]] = relationship(back_populates="item")


class IngestionBatch(Base):
    __tablename__ = "ingestion_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inserted_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[BatchStatus] = mapped_column(
        SAEnum(BatchStatus, name="batch_status"), nullable=False, default=BatchStatus.processing
    )
    error_report: Mapped[Any | None] = mapped_column(_json_type(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DailySale(Base):
    __tablename__ = "daily_sales"
    __table_args__ = (
        UniqueConstraint("item_id", "sale_date", name="uq_daily_sales_item_date"),
        CheckConstraint("qty_sold >= 0", name="ck_daily_sales_sold_non_negative"),
        CheckConstraint(
            "qty_prepared IS NULL OR qty_prepared >= 0",
            name="ck_daily_sales_prepared_non_negative",
        ),
        CheckConstraint(
            "qty_wasted IS NULL OR qty_wasted >= 0",
            name="ck_daily_sales_wasted_non_negative",
        ),
        CheckConstraint(
            "qty_prepared IS NULL OR qty_sold <= qty_prepared",
            name="ck_daily_sales_sold_le_prepared",
        ),
        CheckConstraint(
            "qty_prepared IS NULL OR qty_wasted IS NULL "
            "OR qty_sold + qty_wasted = qty_prepared",
            name="ck_daily_sales_waste_balance",
        ),
        Index("idx_sales_item_date", "item_id", "sale_date"),
        Index("idx_sales_date", "sale_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), nullable=False)
    sale_date: Mapped[date] = mapped_column(Date, nullable=False)
    qty_prepared: Mapped[int | None] = mapped_column(Integer, nullable=True)
    qty_sold: Mapped[int] = mapped_column(Integer, nullable=False)
    qty_wasted: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stockout_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source: Mapped[SalesSource] = mapped_column(
        SAEnum(SalesSource, name="sales_source"), nullable=False, default=SalesSource.form
    )
    batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingestion_batches.id"), nullable=True
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    item: Mapped[MenuItem] = relationship(back_populates="sales")


class CalendarEvent(Base):
    __tablename__ = "calendar_events"
    __table_args__ = (
        UniqueConstraint("event_date", "name", name="uq_calendar_events_date_name"),
        CheckConstraint("footfall_multiplier > 0", name="ck_calendar_events_multiplier_positive"),
        Index("idx_events_date", "event_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[EventType] = mapped_column(
        SAEnum(EventType, name="event_type"), nullable=False, default=EventType.other
    )
    footfall_multiplier: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), nullable=False, default=Decimal("1.00")
    )
    canteen_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    effects: Mapped[list[EventItemEffect]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )


class EventItemEffect(Base):
    __tablename__ = "event_item_effects"

    event_id: Mapped[int] = mapped_column(
        ForeignKey("calendar_events.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[int] = mapped_column(
        ForeignKey("menu_items.id", ondelete="CASCADE"), primary_key=True
    )
    multiplier: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), nullable=False, default=Decimal("1.00")
    )

    event: Mapped[CalendarEvent] = relationship(back_populates="effects")


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    trained_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    trained_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    params: Mapped[Any | None] = mapped_column(_json_type(), nullable=True)
    metrics: Mapped[Any | None] = mapped_column(_json_type(), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Forecast(Base):
    __tablename__ = "forecasts"
    __table_args__ = (
        UniqueConstraint("item_id", "forecast_date", name="uq_forecasts_item_date"),
        CheckConstraint("p50_qty >= 0", name="ck_forecasts_p50_non_negative"),
        CheckConstraint("p10_qty IS NULL OR p10_qty >= 0", name="ck_forecasts_p10_non_negative"),
        CheckConstraint("p90_qty IS NULL OR p90_qty >= 0", name="ck_forecasts_p90_non_negative"),
        CheckConstraint(
            "recommended_prep_qty >= 0", name="ck_forecasts_prep_non_negative"
        ),
        Index("idx_forecasts_date", "forecast_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), nullable=False)
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    model_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("model_versions.id"), nullable=True
    )
    p10_qty: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    p50_qty: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    p90_qty: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    recommended_prep_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    override_prep_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    drivers: Mapped[Any | None] = mapped_column(_json_type(), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    item: Mapped[MenuItem] = relationship(back_populates="forecasts")
    model_version: Mapped[ModelVersion | None] = relationship()
