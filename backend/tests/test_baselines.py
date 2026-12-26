from datetime import date, timedelta

from app.ml.baselines import EventInput, predict_demand
from app.ml.features import build_feature_row

# 2026-01-05 is a Monday.
MONDAY = date(2026, 1, 5)


def _daily_history(start: date, days: int, value_by_weekday: dict[int, float]) -> list[tuple[date, float]]:
    return [
        (start + timedelta(days=offset), value_by_weekday[(start + timedelta(days=offset)).weekday()])
        for offset in range(days)
    ]


def test_same_weekday_average_and_zero_variance_buffer():
    history = _daily_history(
        MONDAY,
        28,
        {0: 100, 1: 80, 2: 60, 3: 50, 4: 40, 5: 30, 6: 20},
    )
    target = MONDAY + timedelta(days=28)  # a Monday
    result = predict_demand(target, history)

    assert result.p50 == 100.0
    assert result.p90 == 110.0  # +10% safety buffer when std == 0
    assert result.p10 == 100.0
    assert result.recommended_prep == 110
    assert result.drivers["weekday"] == "Mon"
    assert result.drivers["basis"] == "same_weekday_avg"
    assert result.drivers["samples_used"] == 4
    assert result.drivers["events"] == []
    assert result.fallback is None


def test_event_multiplier_scales_forecast_and_prep():
    history = [(MONDAY + timedelta(days=offset), 50.0) for offset in range(28)]
    target = MONDAY + timedelta(days=28)
    result = predict_demand(
        target, history, [EventInput(name="TechFest", multiplier=1.4, event_type="festival")]
    )

    assert result.p50 == 70.0
    assert result.p90 == 77.0
    assert result.recommended_prep == 77
    assert result.drivers["event_multiplier"] == 1.4
    assert result.drivers["events"][0]["name"] == "TechFest"


def test_prep_is_capped_when_p90_exceeds_recent_max_buffer():
    # Mondays in the 28-day history: 0, 100, 100, 100 -> mean 75, sample std 50,
    # p90 = 75 + 1.2816 * 50 = 139.08, recent max = 100 -> cap = 120.
    history: list[tuple[date, float]] = []
    for offset in range(28):
        if offset % 7 == 0:
            value = 0.0 if offset == 0 else 100.0
        else:
            value = 50.0
        history.append((MONDAY + timedelta(days=offset), value))

    target = MONDAY + timedelta(days=28)
    result = predict_demand(target, history)

    assert result.p50 == 75.0
    assert result.p90 == 139.08
    assert result.drivers["prep_cap"] == 120
    assert result.recommended_prep == 120
    assert result.drivers["prep_capped"] is True


def test_closed_holiday_returns_zero():
    history = [(MONDAY + timedelta(days=offset), 50.0) for offset in range(28)]
    result = predict_demand(
        MONDAY + timedelta(days=28),
        history,
        [EventInput(name="Holiday", multiplier=1.0, canteen_closed=True, event_type="holiday")],
    )
    assert (result.p50, result.p90, result.p10, result.recommended_prep) == (0.0, 0.0, 0.0, 0)
    assert result.drivers["holiday_closed"] is True


def test_limited_history_uses_fallback_average():
    # Three days: Tue 10, Wed 20, Thu 30; target is the following Monday.
    history = [
        (date(2026, 1, 6), 10.0),
        (date(2026, 1, 7), 20.0),
        (date(2026, 1, 8), 30.0),
    ]
    result = predict_demand(date(2026, 1, 12), history, min_history_days=14)
    assert result.fallback == "limited_history"
    assert result.p50 == 20.0
    assert result.drivers["history_days"] == 3
    assert result.drivers["basis"] == "recent_avg"
    assert result.recommended_prep == 33  # ceil(20 + 1.2816 * 10)


def test_no_history_returns_zero_and_label():
    result = predict_demand(date(2026, 1, 12), [])
    assert (result.p50, result.recommended_prep) == (0.0, 0)
    assert result.fallback == "no_history"
    assert result.drivers["basis"] == "no_history"


def test_history_after_target_is_ignored():
    history = [(MONDAY + timedelta(days=offset), 40.0) for offset in range(21)]
    history.append((MONDAY + timedelta(days=21), 999.0))  # the target day itself
    result = predict_demand(MONDAY + timedelta(days=21), history)
    assert result.p50 == 40.0


def test_feature_row_lags_and_rolling_stats():
    history = [
        (date(2026, 1, 2), 15.0),  # Friday
        (date(2026, 1, 8), 20.0),  # Thursday
    ]
    features = build_feature_row(date(2026, 1, 9), history, event_multiplier=1.25)

    assert features["day_of_week"] == 4  # Friday
    assert features["lag_1"] == 20.0
    assert features["lag_7"] == 15.0
    assert features["lag_14"] is None
    assert features["rolling_7_mean"] == 17.5
    assert features["same_weekday_mean_4w"] == 15.0
    assert features["event_multiplier"] == 1.25
