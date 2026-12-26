"""Pydantic request/response schemas (the API contract)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.time import today as current_date
from app.models import EventType, SalesSource, UserRole


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _strip_required(value: str | None, field_name: str) -> str:
    if value is None:
        raise ValueError(f"{field_name} is required")
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError(f"{field_name} cannot be blank")
    return cleaned


# ---------------------------------------------------------------------------
# Auth / users
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)


class UserOut(ORMModel):
    id: int
    name: str
    email: str
    role: UserRole
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------------------------------------------------------------------------
# Menu items
# ---------------------------------------------------------------------------


class ItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=60)
    unit: str = Field(default="plate", min_length=1, max_length=30)
    shelf_life_days: int | None = Field(default=None, ge=0, le=365)

    @field_validator("name", "category", "unit")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        return _strip_required(value, "value")


class ItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, min_length=1, max_length=60)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    shelf_life_days: int | None = Field(default=None, ge=0, le=365)
    is_active: bool | None = None

    @field_validator("name", "category", "unit")
    @classmethod
    def _clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value, "value")


class ItemOut(ORMModel):
    id: int
    name: str
    category: str
    unit: str
    shelf_life_days: int | None
    is_active: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Sales
# ---------------------------------------------------------------------------


class SaleBase(BaseModel):
    qty_prepared: int | None = Field(default=None, ge=0)
    qty_sold: int = Field(ge=0)
    qty_wasted: int | None = Field(default=None, ge=0)
    stockout_flag: bool | None = None

    def normalized(self) -> tuple[int | None, int, int | None, bool]:
        """Derive missing prepared/wasted/stockout and validate the balance."""
        prepared = self.qty_prepared
        sold = self.qty_sold
        wasted = self.qty_wasted

        if prepared is not None and wasted is None:
            if sold > prepared:
                raise ValueError("qty_sold cannot exceed qty_prepared")
            wasted = prepared - sold

        if prepared is None and wasted is not None:
            prepared = sold + wasted

        if prepared is not None and wasted is not None and sold + wasted != prepared:
            raise ValueError("qty_sold + qty_wasted must equal qty_prepared")

        if self.stockout_flag is None:
            stockout = bool(prepared is not None and prepared > 0 and sold >= prepared)
        else:
            stockout = self.stockout_flag

        return prepared, sold, wasted, stockout


class SaleCreate(SaleBase):
    item_id: int
    sale_date: date

    @model_validator(mode="after")
    def _validate_sale(self) -> SaleCreate:
        if self.sale_date > current_date():
            raise ValueError("sale_date cannot be in the future")
        self.normalized()
        return self


class SaleOut(BaseModel):
    id: int
    item_id: int
    item_name: str
    sale_date: date
    qty_prepared: int | None
    qty_sold: int
    qty_wasted: int | None
    stockout_flag: bool
    source: SalesSource
    batch_id: int | None
    created_by: int | None
    created_at: datetime
    updated_at: datetime


class RowError(BaseModel):
    row: int
    error: str


class SalesImportResult(BaseModel):
    batch_id: int
    filename: str
    status: str
    total_rows: int
    inserted_rows: int
    updated_rows: int
    failed_rows: int
    errors: list[RowError] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Calendar events
# ---------------------------------------------------------------------------


class EventItemEffectIn(BaseModel):
    item_id: int
    multiplier: float = Field(gt=0, le=10)


class EventItemEffectOut(BaseModel):
    item_id: int
    multiplier: float


class EventCreate(BaseModel):
    event_date: date
    end_date: date | None = None
    name: str = Field(min_length=1, max_length=120)
    event_type: EventType = EventType.other
    footfall_multiplier: float = Field(default=1.0, gt=0, le=10)
    canteen_closed: bool = False
    notes: str | None = Field(default=None, max_length=1000)
    items: list[EventItemEffectIn] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return _strip_required(value, "name")

    @model_validator(mode="after")
    def _validate_range(self) -> EventCreate:
        if self.end_date is not None and self.end_date < self.event_date:
            raise ValueError("end_date must be on or after event_date")
        return self


class EventUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    event_type: EventType | None = None
    footfall_multiplier: float | None = Field(default=None, gt=0, le=10)
    canteen_closed: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)
    items: list[EventItemEffectIn] | None = None

    @field_validator("name")
    @classmethod
    def _clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value, "name")


class EventOut(BaseModel):
    id: int
    event_date: date
    name: str
    event_type: EventType
    footfall_multiplier: float
    canteen_closed: bool
    notes: str | None
    created_by: int | None
    created_at: datetime
    items: list[EventItemEffectOut] = Field(default_factory=list)


class EventBrief(BaseModel):
    id: int
    name: str
    event_type: EventType
    footfall_multiplier: float
    canteen_closed: bool


# ---------------------------------------------------------------------------
# Forecasts
# ---------------------------------------------------------------------------


class ForecastItemOut(BaseModel):
    id: int
    item_id: int
    item_name: str
    category: str
    p10_qty: float | None
    p50_qty: float
    p90_qty: float | None
    recommended_prep_qty: int
    override_prep_qty: int | None
    final_prep_qty: int
    drivers: dict[str, Any] = Field(default_factory=dict)


class ForecastResponse(BaseModel):
    forecast_date: date
    model_version: str | None
    is_holiday_closed: bool
    events: list[EventBrief] = Field(default_factory=list)
    generated_at: datetime | None
    items: list[ForecastItemOut] = Field(default_factory=list)


class ForecastRunResponse(BaseModel):
    forecast_date: date
    items_forecast: int
    model_version: str
    is_holiday_closed: bool
    generated_at: datetime


class ForecastOverrideRequest(BaseModel):
    override_prep_qty: int | None = Field(default=None, ge=0, le=100_000)


# ---------------------------------------------------------------------------
# Models / retraining
# ---------------------------------------------------------------------------


class ModelVersionOut(ORMModel):
    id: int
    version: str
    algorithm: str
    trained_from: date | None
    trained_to: date | None
    params: dict[str, Any] | None
    metrics: dict[str, Any] | None
    is_active: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


class TopWastedItem(BaseModel):
    item_id: int
    item_name: str
    qty_prepared: int
    qty_wasted: int
    waste_pct: float | None


class ForecastMetrics(BaseModel):
    evaluated_pairs: int
    mae: float | None
    wmae: float | None
    smape: float | None
    bias_pct: float | None


class DashboardSummary(BaseModel):
    from_date: date
    to_date: date
    total_records: int
    total_prepared: int
    total_sold: int
    total_wasted: int
    waste_pct: float | None
    stockout_rate: float | None
    forecast: ForecastMetrics
    top_wasted_items: list[TopWastedItem] = Field(default_factory=list)
