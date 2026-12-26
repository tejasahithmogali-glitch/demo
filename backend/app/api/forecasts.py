"""Forecasts: read stored forecasts, generate on demand, manager override."""

from datetime import date

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession, ManagerUser
from app.core.exceptions import InvalidInputError
from app.core.time import today, tomorrow
from app.schemas import (
    ForecastItemOut,
    ForecastOverrideRequest,
    ForecastResponse,
    ForecastRunResponse,
)
from app.services.forecast_engine import (
    forecast_item_to_out,
    get_forecast_response,
    override_forecast,
    run_forecast_for_date,
)

router = APIRouter(prefix="/forecasts", tags=["forecasts"])


@router.get("", response_model=ForecastResponse)
def get_forecast(
    db: DbSession,
    _: CurrentUser,
    target_date: date | None = Query(None, alias="date"),
) -> ForecastResponse:
    return get_forecast_response(db, target_date or tomorrow())


@router.post("/run", response_model=ForecastRunResponse)
def run_forecast(
    db: DbSession,
    _: ManagerUser,
    target_date: date | None = Query(None, alias="date"),
) -> ForecastRunResponse:
    resolved = target_date or tomorrow()
    if resolved < today():
        raise InvalidInputError("Cannot generate a forecast for a past date")
    return run_forecast_for_date(db, resolved)


@router.patch("/{forecast_id}/override", response_model=ForecastItemOut)
def set_override(
    forecast_id: int,
    payload: ForecastOverrideRequest,
    db: DbSession,
    _: ManagerUser,
) -> ForecastItemOut:
    forecast, item = override_forecast(db, forecast_id, payload.override_prep_qty)
    return forecast_item_to_out(forecast, item)
