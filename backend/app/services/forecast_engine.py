"""Forecast orchestration: load data, run the model, upsert forecasts, serve them."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.core.time import utcnow
from app.ml.backtest import BASELINE_ALGORITHM
from app.ml.baselines import predict_demand
from app.models import (
    CalendarEvent,
    DailySale,
    Forecast,
    MenuItem,
    ModelVersion,
)
from app.schemas import (
    EventBrief,
    ForecastItemOut,
    ForecastResponse,
    ForecastRunResponse,
)
from app.services.events import resolve_event_inputs


def get_active_model(db: Session) -> ModelVersion:
    """Return the active model version, creating a baseline placeholder if none."""
    model = db.scalar(
        select(ModelVersion)
        .where(ModelVersion.is_active.is_(True))
        .order_by(ModelVersion.created_at.desc(), ModelVersion.id.desc())
    )
    if model is None:
        existing = db.scalar(select(func.count(ModelVersion.id))) or 0
        model = ModelVersion(
            version=f"baseline-v{existing + 1}",
            algorithm=BASELINE_ALGORITHM,
            params={"z90": 1.2816, "same_weekday_window": 4},
            is_active=True,
        )
        db.add(model)
        db.flush()
    return model


def run_forecast_for_date(db: Session, target_date: date) -> ForecastRunResponse:
    """Generate and store forecasts for every active item on `target_date`."""
    settings = get_settings()
    model = get_active_model(db)

    items = list(
        db.scalars(
            select(MenuItem).where(MenuItem.is_active.is_(True)).order_by(MenuItem.id)
        )
    )
    events = list(
        db.scalars(
            select(CalendarEvent)
            .where(CalendarEvent.event_date == target_date)
            .order_by(CalendarEvent.id)
            .options(selectinload(CalendarEvent.effects))
        )
    )
    closed_dates = set(
        db.scalars(select(CalendarEvent.event_date).where(CalendarEvent.canteen_closed.is_(True)))
    )

    sale_rows = db.execute(
        select(DailySale.item_id, DailySale.sale_date, DailySale.qty_sold)
        .where(DailySale.sale_date < target_date)
        .order_by(DailySale.sale_date)
    ).all()
    history_by_item: dict[int, list[tuple[date, float]]] = defaultdict(list)
    for item_id, sale_date, qty_sold in sale_rows:
        if sale_date in closed_dates:
            continue
        history_by_item[item_id].append((sale_date, float(qty_sold)))

    existing = {
        forecast.item_id: forecast
        for forecast in db.scalars(
            select(Forecast).where(Forecast.forecast_date == target_date)
        )
    }
    now = utcnow()

    for item in items:
        event_inputs = resolve_event_inputs(events, item.id)
        prediction = predict_demand(
            target_date,
            history_by_item.get(item.id, []),
            event_inputs,
            prep_cap_multiplier=settings.prep_cap_multiplier,
            min_history_days=settings.min_history_days,
        )

        forecast = existing.get(item.id)
        if forecast is None:
            forecast = Forecast(item_id=item.id, forecast_date=target_date)
            db.add(forecast)

        forecast.model_version_id = model.id
        forecast.p10_qty = Decimal(str(prediction.p10))
        forecast.p50_qty = Decimal(str(prediction.p50))
        forecast.p90_qty = Decimal(str(prediction.p90))
        forecast.recommended_prep_qty = prediction.recommended_prep
        forecast.drivers = prediction.drivers
        forecast.generated_at = now
        # override_prep_qty is intentionally preserved across re-runs.

    db.commit()

    return ForecastRunResponse(
        forecast_date=target_date,
        items_forecast=len(items),
        model_version=model.version,
        is_holiday_closed=any(event.canteen_closed for event in events),
        generated_at=now,
    )


def forecast_item_to_out(forecast: Forecast, item: MenuItem) -> ForecastItemOut:
    final_prep = (
        forecast.override_prep_qty
        if forecast.override_prep_qty is not None
        else forecast.recommended_prep_qty
    )
    return ForecastItemOut(
        id=forecast.id,
        item_id=item.id,
        item_name=item.name,
        category=item.category,
        p10_qty=float(forecast.p10_qty) if forecast.p10_qty is not None else None,
        p50_qty=float(forecast.p50_qty),
        p90_qty=float(forecast.p90_qty) if forecast.p90_qty is not None else None,
        recommended_prep_qty=forecast.recommended_prep_qty,
        override_prep_qty=forecast.override_prep_qty,
        final_prep_qty=final_prep,
        drivers=forecast.drivers or {},
    )


def get_forecast_response(db: Session, target_date: date) -> ForecastResponse:
    rows = db.execute(
        select(Forecast, MenuItem)
        .join(MenuItem, Forecast.item_id == MenuItem.id)
        .where(
            Forecast.forecast_date == target_date,
            MenuItem.is_active.is_(True),
        )
        .order_by(MenuItem.id)
    ).all()

    events = list(
        db.scalars(
            select(CalendarEvent)
            .where(CalendarEvent.event_date == target_date)
            .order_by(CalendarEvent.id)
        )
    )
    event_briefs = [
        EventBrief(
            id=event.id,
            name=event.name,
            event_type=event.event_type,
            footfall_multiplier=float(event.footfall_multiplier),
            canteen_closed=event.canteen_closed,
        )
        for event in events
    ]

    model_version: str | None = None
    generated_at = None
    if rows:
        generated_at = max(forecast.generated_at for forecast, _ in rows)
        model_ids = {forecast.model_version_id for forecast, _ in rows if forecast.model_version_id}
        if model_ids:
            latest_model = db.scalar(
                select(ModelVersion)
                .where(ModelVersion.id.in_(model_ids))
                .order_by(ModelVersion.id.desc())
            )
            if latest_model is not None:
                model_version = latest_model.version

    return ForecastResponse(
        forecast_date=target_date,
        model_version=model_version,
        is_holiday_closed=any(event.canteen_closed for event in events),
        events=event_briefs,
        generated_at=generated_at,
        items=[forecast_item_to_out(forecast, item) for forecast, item in rows],
    )


def override_forecast(
    db: Session, forecast_id: int, override_prep_qty: int | None
) -> tuple[Forecast, MenuItem]:
    forecast = db.get(Forecast, forecast_id)
    if forecast is None:
        raise NotFoundError(f"Forecast {forecast_id} not found")
    forecast.override_prep_qty = override_prep_qty
    db.commit()
    db.refresh(forecast)
    item = db.get(MenuItem, forecast.item_id)
    if item is None:  # pragma: no cover - FK protects this
        raise NotFoundError(f"Menu item {forecast.item_id} not found")
    return forecast, item
