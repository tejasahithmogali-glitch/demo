"""Baseline demand forecaster: same-weekday 4-week average x event multiplier.

Pure Python (no DB, no I/O) so it is easy to test, reuse in backtests and
replace later with Rohit's ML model behind the same interface.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Iterable

WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
Z90 = 1.2816  # ~90th percentile of a normal distribution
SAME_WEEKDAY_WINDOW = 4  # use the last 4 occurrences of the target weekday


@dataclass(frozen=True)
class EventInput:
    """A calendar event already resolved for one item (effective multiplier)."""

    name: str
    multiplier: float = 1.0
    canteen_closed: bool = False
    event_type: str = "other"


@dataclass
class BaselinePrediction:
    p10: float
    p50: float
    p90: float
    recommended_prep: int
    drivers: dict[str, Any]
    fallback: str | None = None


def _event_drivers(events: list[EventInput]) -> list[dict[str, Any]]:
    return [
        {
            "name": event.name,
            "type": event.event_type,
            "multiplier": round(event.multiplier, 3),
            "canteen_closed": event.canteen_closed,
        }
        for event in events
    ]


def predict_demand(
    target_date: date,
    history: Iterable[tuple[date, float]],
    events: Iterable[EventInput] = (),
    *,
    prep_cap_multiplier: float = 1.2,
    min_history_days: int = 14,
) -> BaselinePrediction:
    """Forecast demand for one item on one day.

    history: (sale_date, qty_sold) pairs for this item; dates after the target
             are ignored. Days the canteen was closed must already be excluded.
    events:  events on the target date with their effective multiplier.
    """
    event_list = list(events)
    event_drivers = _event_drivers(event_list)

    # 1. Closed holiday -> zero forecast, zero prep.
    if any(event.canteen_closed for event in event_list):
        return BaselinePrediction(
            p10=0.0,
            p50=0.0,
            p90=0.0,
            recommended_prep=0,
            drivers={"holiday_closed": True, "events": event_drivers},
            fallback=None,
        )

    event_multiplier = 1.0
    for event in event_list:
        event_multiplier *= max(0.0, event.multiplier)

    hist = sorted(
        ((day, float(qty)) for day, qty in history if day < target_date),
        key=lambda pair: pair[0],
    )
    weekday = target_date.weekday()
    weekday_name = WEEKDAY_NAMES[weekday]

    # 2. No history at all -> cannot forecast; manager sets prep manually.
    if not hist:
        return BaselinePrediction(
            p10=0.0,
            p50=0.0,
            p90=0.0,
            recommended_prep=0,
            drivers={
                "weekday": weekday_name,
                "basis": "no_history",
                "event_multiplier": round(event_multiplier, 3),
                "events": event_drivers,
                "fallback": "no_history",
                "note": "No sales history for this item; set prep manually.",
            },
            fallback="no_history",
        )

    history_days = len(hist)
    fallback: str | None = None
    if history_days < min_history_days:
        fallback = "limited_history"

    # 3. Baseline value: mean of the last 4 same-weekday sales.
    same_weekday = [qty for day, qty in reversed(hist) if day.weekday() == weekday][
        :SAME_WEEKDAY_WINDOW
    ]
    if same_weekday:
        values = same_weekday
        basis = "same_weekday_avg"
    else:
        values = [qty for _, qty in hist[-14:]]
        basis = "recent_avg"

    mean = statistics.fmean(values)
    std = statistics.stdev(values) if len(values) > 1 else 0.0

    # 4. Prediction interval (normal approximation around the baseline mean).
    p50_raw = mean
    p90_raw = mean + Z90 * std
    p10_raw = max(0.0, mean - Z90 * std)
    if p90_raw <= mean:
        # Zero variance: add a small 10% safety buffer for the upper bound.
        p90_raw = mean * 1.10

    # 5. Apply the event / holiday-adjacent footfall multiplier.
    p50 = max(0.0, p50_raw * event_multiplier)
    p90 = max(p50, p90_raw * event_multiplier)
    p10 = max(0.0, min(p50, p10_raw * event_multiplier))

    # 6. Recent context (used for the prep cap and for the "why" chips).
    recent_cut = target_date - timedelta(days=28)
    recent = [qty for day, qty in hist if day >= recent_cut]
    if not recent:
        recent = [qty for _, qty in hist]
    recent_max = max(recent)

    week_cut = target_date - timedelta(days=7)
    last_week = [qty for day, qty in hist if day >= week_cut]
    if not last_week:
        last_week = [qty for _, qty in hist[-7:]]
    recent_avg_7d = statistics.fmean(last_week)

    # 7. Recommended prep = ceil(p90), capped to avoid wild over-prep.
    prep_cap = math.ceil(
        round(recent_max * prep_cap_multiplier * max(1.0, event_multiplier), 6)
    )
    raw_prep = math.ceil(round(p90, 2))
    recommended_prep = min(raw_prep, prep_cap)
    recommended_prep = max(recommended_prep, math.ceil(round(p50, 2)))

    drivers: dict[str, Any] = {
        "weekday": weekday_name,
        "basis": basis,
        "basis_avg": round(mean, 2),
        "samples_used": len(values),
        "event_multiplier": round(event_multiplier, 3),
        "events": event_drivers,
        "recent_avg_7d": round(recent_avg_7d, 2),
        "recent_max_28d": round(recent_max, 2),
        "prep_cap": prep_cap,
        "prep_capped": recommended_prep < raw_prep,
    }
    if fallback:
        drivers["fallback"] = fallback
        drivers["history_days"] = history_days
        drivers["note"] = "Limited history; using a simple average."

    return BaselinePrediction(
        p10=round(p10, 2),
        p50=round(p50, 2),
        p90=round(p90, 2),
        recommended_prep=recommended_prep,
        drivers=drivers,
        fallback=fallback,
    )
