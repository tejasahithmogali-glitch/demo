"""Dashboard aggregates: waste %, stockouts, forecast accuracy."""

from datetime import date, timedelta

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import InvalidInputError
from app.core.time import today
from app.schemas import DashboardSummary
from app.services.accuracy import get_dashboard_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(
    db: DbSession,
    _: CurrentUser,
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
) -> DashboardSummary:
    end = to_date or today()
    start = from_date or (end - timedelta(days=13))
    if start > end:
        raise InvalidInputError("'from' must be on or before 'to'")
    return get_dashboard_summary(db, start, end)
