"""Feature builder — handoff point for Rohit's ML model.

`build_feature_row` converts one item's history + calendar context into a flat
dict of features for a target date. The baseline model does not need it, but
the ML model (e.g. LightGBM quantile) will train on these columns.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Iterable

from app.ml.baselines import WEEKDAY_NAMES


def build_feature_row(
    target_date: date,
    history: Iterable[tuple[date, float]],
    *,
    event_multiplier: float = 1.0,
    is_holiday_eve: bool = False,
    is_holiday_after: bool = False,
) -> dict[str, Any]:
    """Build one feature row for `target_date` using only earlier sales.

    Missing lag values are returned as None so tree models can treat them as
    NaN instead of silently learning "zero sales".
    """
    by_date = {day: float(qty) for day, qty in history if day < target_date}
    ordered = sorted(by_date.items())

    def lag(days: int) -> float | None:
        return by_date.get(target_date - timedelta(days=days))

    def rolling_mean(window: int) -> float | None:
        values = [by_date[d] for d in (target_date - timedelta(days=i) for i in range(1, window + 1)) if d in by_date]
        return round(sum(values) / len(values), 3) if values else None

    same_weekday = [
        qty for day, qty in reversed(ordered) if day.weekday() == target_date.weekday()
    ][:4]

    recent = [qty for day, qty in ordered if day >= target_date - timedelta(days=7)]
    previous = [
        qty
        for day, qty in ordered
        if target_date - timedelta(days=14) <= day < target_date - timedelta(days=7)
    ]
    trend = None
    if recent and previous:
        trend = round((sum(recent) / len(recent)) / max(sum(previous) / len(previous), 1e-9), 3)

    return {
        "day_of_week": target_date.weekday(),
        "is_weekend": int(target_date.weekday() >= 5),
        "lag_1": lag(1),
        "lag_7": lag(7),
        "lag_14": lag(14),
        "lag_28": lag(28),
        "rolling_7_mean": rolling_mean(7),
        "rolling_14_mean": rolling_mean(14),
        "rolling_28_mean": rolling_mean(28),
        "same_weekday_mean_4w": round(sum(same_weekday) / len(same_weekday), 3) if same_weekday else None,
        "trend_7_vs_prev_7": trend,
        "event_multiplier": float(event_multiplier),
        "is_holiday_eve": int(is_holiday_eve),
        "is_holiday_after": int(is_holiday_after),
    }


def weekday_name(target_date: date) -> str:
    return WEEKDAY_NAMES[target_date.weekday()]
