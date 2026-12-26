"""Background scheduler: nightly forecast for tomorrow + weekly retrain."""

from __future__ import annotations

import logging
from datetime import timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.time import today
from app.ml.backtest import retrain_baseline
from app.services.forecast_engine import run_forecast_for_date

logger = logging.getLogger("canteen.scheduler")

_scheduler: BackgroundScheduler | None = None


def nightly_forecast_job() -> None:
    """Generate forecasts for tomorrow using the latest sales."""
    with SessionLocal() as db:
        try:
            result = run_forecast_for_date(db, today() + timedelta(days=1))
            logger.info(
                "Nightly forecast stored for %s (%s items, model %s)",
                result.forecast_date,
                result.items_forecast,
                result.model_version,
            )
        except Exception:  # pragma: no cover - background safety net
            logger.exception("Nightly forecast failed")


def weekly_retrain_job() -> None:
    """Re-evaluate the baseline on recent data and register it as active."""
    with SessionLocal() as db:
        try:
            model = retrain_baseline(db)
            logger.info("Weekly retrain complete: %s %s", model.version, model.metrics)
        except Exception:  # pragma: no cover - background safety net
            logger.exception("Weekly retrain failed")


def start_scheduler() -> BackgroundScheduler:
    global _scheduler
    settings = get_settings()
    if _scheduler is not None and _scheduler.running:
        return _scheduler

    sched = BackgroundScheduler(timezone=settings.scheduler_timezone)
    sched.add_job(
        nightly_forecast_job,
        CronTrigger(
            hour=settings.forecast_hour,
            minute=settings.forecast_minute,
            timezone=settings.scheduler_timezone,
        ),
        id="nightly_forecast",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    sched.add_job(
        weekly_retrain_job,
        CronTrigger(
            day_of_week=settings.retrain_day_of_week,
            hour=settings.retrain_hour,
            minute=0,
            timezone=settings.scheduler_timezone,
        ),
        id="weekly_retrain",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    sched.start()
    _scheduler = sched
    logger.info(
        "Scheduler started (nightly %02d:%02d, weekly retrain %s %02d:00 %s)",
        settings.forecast_hour,
        settings.forecast_minute,
        settings.retrain_day_of_week,
        settings.retrain_hour,
        settings.scheduler_timezone,
    )
    return sched


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
