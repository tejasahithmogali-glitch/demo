"""Calendar events & holidays CRUD (multi-day expansion + closure flag)."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, ManagerUser
from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.models import CalendarEvent, EventItemEffect
from app.schemas import (
    EventCreate,
    EventItemEffectOut,
    EventOut,
    EventUpdate,
)
from app.services.events import create_events, validate_item_effects

router = APIRouter(prefix="/events", tags=["events"])


def _event_to_out(event: CalendarEvent) -> EventOut:
    return EventOut(
        id=event.id,
        event_date=event.event_date,
        name=event.name,
        event_type=event.event_type,
        footfall_multiplier=float(event.footfall_multiplier),
        canteen_closed=event.canteen_closed,
        notes=event.notes,
        created_by=event.created_by,
        created_at=event.created_at,
        items=[
            EventItemEffectOut(
                item_id=effect.item_id, multiplier=float(effect.multiplier)
            )
            for effect in event.effects
        ],
    )


def _load_event(db: DbSession, event_id: int) -> CalendarEvent:
    event = db.scalar(
        select(CalendarEvent)
        .where(CalendarEvent.id == event_id)
        .options(selectinload(CalendarEvent.effects))
    )
    if event is None:
        raise NotFoundError(f"Event {event_id} not found")
    return event


@router.get("", response_model=list[EventOut])
def list_events(
    db: DbSession,
    _: CurrentUser,
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
) -> list[EventOut]:
    if from_date is not None and to_date is not None and from_date > to_date:
        raise InvalidInputError("'from' must be on or before 'to'")

    stmt = (
        select(CalendarEvent)
        .options(selectinload(CalendarEvent.effects))
        .order_by(CalendarEvent.event_date, CalendarEvent.id)
    )
    if from_date is not None:
        stmt = stmt.where(CalendarEvent.event_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(CalendarEvent.event_date <= to_date)
    return [_event_to_out(event) for event in db.scalars(stmt)]


@router.post("", response_model=list[EventOut], status_code=status.HTTP_201_CREATED)
def create_event(payload: EventCreate, db: DbSession, user: ManagerUser) -> list[EventOut]:
    events = create_events(db, payload, user)
    ids = [event.id for event in events]
    rows = db.scalars(
        select(CalendarEvent)
        .where(CalendarEvent.id.in_(ids))
        .options(selectinload(CalendarEvent.effects))
        .order_by(CalendarEvent.event_date)
    )
    return [_event_to_out(event) for event in rows]


@router.patch("/{event_id}", response_model=EventOut)
def update_event(
    event_id: int, payload: EventUpdate, db: DbSession, _: ManagerUser
) -> EventOut:
    event = _load_event(db, event_id)
    updates = payload.model_dump(exclude_unset=True)

    for field in ("name", "event_type", "footfall_multiplier", "canteen_closed"):
        if field in updates and updates[field] is None:
            raise InvalidInputError(f"{field} cannot be null")

    new_name = updates.get("name")
    if new_name is not None and new_name.lower() != event.name.lower():
        clash = db.scalar(
            select(CalendarEvent).where(
                CalendarEvent.event_date == event.event_date,
                CalendarEvent.name == new_name,
                CalendarEvent.id != event.id,
            )
        )
        if clash is not None:
            raise ConflictError(
                f"Event '{new_name}' already exists on {event.event_date.isoformat()}"
            )

    if "name" in updates:
        event.name = updates["name"]
    if "event_type" in updates:
        event.event_type = updates["event_type"]
    if "footfall_multiplier" in updates:
        event.footfall_multiplier = Decimal(str(updates["footfall_multiplier"]))
    if "canteen_closed" in updates:
        event.canteen_closed = updates["canteen_closed"]
    if "notes" in updates:
        event.notes = updates["notes"]

    if payload.items is not None:
        validate_item_effects(db, payload.items)
        event.effects.clear()
        event.effects.extend(
            EventItemEffect(
                item_id=item.item_id,
                multiplier=Decimal(str(item.multiplier)),
            )
            for item in payload.items
        )

    db.commit()
    return _event_to_out(_load_event(db, event_id))


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(event_id: int, db: DbSession, _: ManagerUser) -> Response:
    event = _load_event(db, event_id)
    db.delete(event)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
