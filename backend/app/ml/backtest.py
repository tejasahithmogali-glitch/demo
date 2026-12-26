"""Backtesting + model registry for the baseline forecaster."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from statistics import fmean
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.time import today as current_today
from app.ml.baselines import predict_demand
from app.models import CalendarEvent, DailySale, MenuItem, ModelVersion
from app.services.events import resolve_event_inputs

BASELINE_ALGORITHM = "weekday_ma_4w_x_event"
BASELINE_PARAMS = {"z90": 1.2816, "same_weekday_window": 4}


def _summarize(evaluated: list[dict[str, Any]], start_date: date, end_date: date) -> dict[str, Any]:
    n = len(evaluated)
    summary: dict[str, Any] = {
        "n": n,
        "from": start_date.isoformat(),
        "to": end_date.isoformat(),
        "mae": None,
        "wmae": None,
        "smape": None,
        "bias_pct": None,
        "p90_coverage": None,
    }
    if n == 0:
        return summary

    total_actual = sum(point["actual"] for point in evaluated)
    mae = fmean(abs(point["p50"] - point["actual"]) for point in evaluated)
    wmae = (
        sum(abs(point["p50"] - point["actual"]) * point["actual"] for point in evaluated)
        / total_actual
        if total_actual > 0
        else None
    )
    smape_terms = [
        2 * abs(point["actual"] - point["p50"]) / (abs(point["actual"]) + abs(point["p50"]))
        for point in evaluated
        if (abs(point["actual"]) + abs(point["p50"])) > 0
    ]
    smape = fmean(smape_terms) * 100 if smape_terms else None
    bias_pct = (
        sum(point["p50"] - point["actual"] for point in evaluated) / total_actual * 100
        if total_actual > 0
        else None
    )
    coverage = sum(1 for point in evaluated if point["actual"] <= point["p90"]) / n * 100

    summary.update(
        {
            "mae": round(mae, 2),
            "wmae": round(wmae, 2) if wmae is not None else None,
            "smape": round(smape, 2) if smape is not None else None,
            "bias_pct": round(bias_pct, 2) if bias_pct is not None else None,
            "p90_coverage": round(coverage, 2),
        }
    )
    return summary


def run_baseline_backtest(
    db: Session, end_date: date | None = None, lookback_days: int = 14
) -> dict[str, Any]:
    """Rolling-origin evaluation of the baseline over the last `lookback_days`.

    For every target day we forecast using only sales strictly before that day,
    exactly like the live nightly job would have done.
    """
    settings = get_settings()
    end_date = end_date or current_today()
    start_date = end_date - timedelta(days=lookback_days - 1)

    items = list(db.scalars(select(MenuItem).where(MenuItem.is_active.is_(True))))
    if not items:
        return _summarize([], start_date, end_date)

    events_rows = list(
        db.scalars(
            select(CalendarEvent)
            .where(
                CalendarEvent.event_date >= start_date,
                CalendarEvent.event_date <= end_date,
            )
            .options(selectinload(CalendarEvent.effects))
        )
    )
    events_by_date: dict[date, list[CalendarEvent]] = defaultdict(list)
    for event in events_rows:
        events_by_date[event.event_date].append(event)

    closed_dates = set(
        db.scalars(select(CalendarEvent.event_date).where(CalendarEvent.canteen_closed.is_(True)))
    )

    sales = db.execute(
        select(DailySale.item_id, DailySale.sale_date, DailySale.qty_sold)
        .where(DailySale.sale_date <= end_date)
        .order_by(DailySale.sale_date)
    ).all()

    history: dict[int, list[tuple[date, float]]] = defaultdict(list)
    actuals: dict[tuple[int, date], float] = {}
    for item_id, sale_date, qty_sold in sales:
        actuals[(item_id, sale_date)] = float(qty_sold)
        if sale_date not in closed_dates:
            history[item_id].append((sale_date, float(qty_sold)))

    evaluated: list[dict[str, Any]] = []
    for item in items:
        item_history = history.get(item.id, [])
        for offset in range(lookback_days):
            target = start_date + timedelta(days=offset)
            if target in closed_dates:
                continue
            key = (item.id, target)
            if key not in actuals:
                continue
            past = [(day, qty) for day, qty in item_history if day < target]
            events = resolve_event_inputs(events_by_date.get(target, []), item.id)
            prediction = predict_demand(
                target,
                past,
                events,
                prep_cap_multiplier=settings.prep_cap_multiplier,
                min_history_days=settings.min_history_days,
            )
            evaluated.append(
                {
                    "date": target,
                    "item_id": item.id,
                    "actual": actuals[key],
                    "p50": prediction.p50,
                    "p90": prediction.p90,
                }
            )

    return _summarize(evaluated, start_date, end_date)


def retrain_baseline(db: Session) -> ModelVersion:
    """Evaluate the baseline on recent data and register it as the active model."""
    settings = get_settings()
    end_date = current_today()
    metrics = run_baseline_backtest(db, end_date=end_date, lookback_days=14)

    existing = db.scalar(select(func.count(ModelVersion.id))) or 0
    version = f"baseline-v{existing + 1}"

    db.execute(update(ModelVersion).values(is_active=False))
    model = ModelVersion(
        version=version,
        algorithm=BASELINE_ALGORITHM,
        trained_from=date.fromisoformat(metrics["from"]),
        trained_to=end_date,
        params={
            **BASELINE_PARAMS,
            "prep_cap_multiplier": settings.prep_cap_multiplier,
            "min_history_days": settings.min_history_days,
            "lookback_days": 14,
        },
        metrics=metrics,
        is_active=True,
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    return model
