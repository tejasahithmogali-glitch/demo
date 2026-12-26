"""Calendar event helpers: resolving multipliers for forecasting + creating events."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.ml.baselines import EventInput
from app.models import CalendarEvent, EventItemEffect, MenuItem, User
from app.schemas import EventCreate, EventItemEffectIn

MAX_EVENT_SPAN_DAYS = 60


def resolve_event_inputs(events: Iterable[CalendarEvent], item_id: int) -> list[EventInput]:
    """Turn DB events on one date into effective EventInputs for one item.

    An item-specific `event_item_effects` multiplier overrides the event's
    global footfall multiplier for that item.
    """
    resolved: list[EventInput] = []
    for event in events:
        multiplier = float(event.footfall_multiplier)
        for effect in event.effects:
            if effect.item_id == item_id:
                multiplier = float(effect.multiplier)
                break
        resolved.append(
            EventInput(
                name=event.name,
                multiplier=multiplier,
                canteen_closed=bool(event.canteen_closed),
                event_type=event.event_type.value,
            )
        )
    return resolved


def validate_item_effects(db: Session, items: list[EventItemEffectIn]) -> None:
    ids = [item.item_id for item in items]
    if len(set(ids)) != len(ids):
        raise InvalidInputError("Duplicate item_id in event items")
    if ids:
        found = set(db.scalars(select(MenuItem.id).where(MenuItem.id.in_(ids))))
        missing = sorted(set(ids) - found)
        if missing:
            raise NotFoundError(f"Unknown menu item id(s): {missing}")


def create_events(db: Session, payload: EventCreate, user: User) -> list[CalendarEvent]:
    """Create one event row per day in the (optional) date range."""
    end = payload.end_date or payload.event_date
    span = (end - payload.event_date).days + 1
    if span > MAX_EVENT_SPAN_DAYS:
        raise InvalidInputError(f"An event can span at most {MAX_EVENT_SPAN_DAYS} days")

    dates = [payload.event_date + timedelta(days=offset) for offset in range(span)]
    existing = db.scalars(
        select(CalendarEvent.event_date).where(
            CalendarEvent.name == payload.name,
            CalendarEvent.event_date.in_(dates),
        )
    ).all()
    if existing:
        listed = ", ".join(day.isoformat() for day in sorted(existing))
        raise ConflictError(f"Event '{payload.name}' already exists on {listed}")

    validate_item_effects(db, payload.items)

    events: list[CalendarEvent] = []
    for day in dates:
        event = CalendarEvent(
            event_date=day,
            name=payload.name,
            event_type=payload.event_type,
            footfall_multiplier=Decimal(str(payload.footfall_multiplier)),
            canteen_closed=payload.canteen_closed,
            notes=payload.notes,
            created_by=user.id,
        )
        event.effects = [
            EventItemEffect(
                item_id=item.item_id,
                multiplier=Decimal(str(item.multiplier)),
            )
            for item in payload.items
        ]
        db.add(event)
        events.append(event)

    db.commit()
    for event in events:
        db.refresh(event)
    return events
