"""Shared time helpers so date logic is easy to test."""

from datetime import date, datetime, timedelta, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def today() -> date:
    return date.today()


def tomorrow() -> date:
    return date.today() + timedelta(days=1)


def yesterday() -> date:
    return date.today() - timedelta(days=1)
