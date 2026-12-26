"""Seed the database with demo users, menu items, events and 60 days of sales.

Usage (from backend/):
    python -m app.seed              # create tables if missing, seed empty tables, forecast tomorrow
    python -m app.seed --reset      # drop all tables, recreate, reseed
    python -m app.seed --no-demo    # only users, menu items and events (no generated sales)
"""

from __future__ import annotations

import argparse
import random
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import Base, SessionLocal, engine
from app.core.security import hash_password
from app.core.time import today
from app.ml.backtest import retrain_baseline
from app.models import (
    CalendarEvent,
    DailySale,
    EventType,
    MenuItem,
    ModelVersion,
    SalesSource,
    User,
    UserRole,
)
from app.services.forecast_engine import run_forecast_for_date

DEMO_USERS = [
    {
        "name": "Teja Admin",
        "email": "admin@canteen.local",
        "password": "Admin@123",
        "role": UserRole.admin,
    },
    {
        "name": "Canteen Manager",
        "email": "manager@canteen.local",
        "password": "Manager@123",
        "role": UserRole.manager,
    },
    {
        "name": "Canteen Staff",
        "email": "staff@canteen.local",
        "password": "Staff@123",
        "role": UserRole.staff,
    },
]

# name, category, unit, shelf_life_days, base daily demand
DEMO_ITEMS = [
    ("Masala Dosa", "breakfast", "plate", 1, 52),
    ("Idli Vada", "breakfast", "plate", 1, 48),
    ("Poha", "breakfast", "plate", 1, 34),
    ("Veg Fried Rice", "lunch", "plate", 1, 64),
    ("Paneer Butter Masala", "lunch", "plate", 1, 42),
    ("Roti Curry", "lunch", "plate", 1, 56),
    ("Veg Biryani", "lunch", "plate", 1, 50),
    ("Chole Bhature", "lunch", "plate", 1, 44),
    ("Curd Rice", "lunch", "plate", 1, 30),
    ("Samosa", "snack", "piece", 2, 82),
    ("Veg Puff", "snack", "piece", 2, 48),
    ("Masala Chai", "beverage", "cup", 1, 140),
    ("Filter Coffee", "beverage", "cup", 1, 112),
    ("Cold Drink", "beverage", "bottle", 30, 70),
]

# Mon..Sun footfall factor
WEEKDAY_FACTORS = (1.00, 1.03, 1.05, 1.02, 0.95, 0.80, 0.45)


def _seed_users(db: Session) -> int:
    created = 0
    for spec in DEMO_USERS:
        existing = db.scalar(
            select(User).where(func.lower(User.email) == spec["email"].lower())
        )
        if existing is None:
            db.add(
                User(
                    name=spec["name"],
                    email=spec["email"],
                    password_hash=hash_password(spec["password"]),
                    role=spec["role"],
                )
            )
            created += 1
    db.commit()
    return created


def _seed_items(db: Session) -> int:
    existing_names = {name.lower() for name in db.scalars(select(MenuItem.name))}
    created = 0
    for name, category, unit, shelf_life_days, _ in DEMO_ITEMS:
        if name.lower() in existing_names:
            continue
        db.add(
            MenuItem(
                name=name,
                category=category,
                unit=unit,
                shelf_life_days=shelf_life_days,
            )
        )
        created += 1
    db.commit()
    return created


def _seed_events(db: Session, anchor: date) -> int:
    if (db.scalar(select(func.count(CalendarEvent.id))) or 0) > 0:
        return 0

    admin = db.scalar(select(User).where(User.role == UserRole.admin))
    created_by = admin.id if admin else None

    specs: list[dict] = [
        # Past events inside the demo history so the forecast/backtest sees them.
        {
            "event_date": anchor - timedelta(days=20),
            "name": "Founders Day Holiday",
            "event_type": EventType.holiday,
            "footfall_multiplier": 1.0,
            "canteen_closed": True,
            "notes": "Canteen closed",
        },
        {
            "event_date": anchor - timedelta(days=12),
            "name": "TechFest",
            "event_type": EventType.festival,
            "footfall_multiplier": 1.4,
            "canteen_closed": False,
            "notes": "Annual tech fest - 40% more footfall",
        },
        {
            "event_date": anchor + timedelta(days=1),
            "name": "Campus Fest",
            "event_type": EventType.festival,
            "footfall_multiplier": 1.4,
            "canteen_closed": False,
            "notes": "Expected 40% higher footfall",
        },
        {
            "event_date": anchor + timedelta(days=5),
            "name": "Institute Holiday",
            "event_type": EventType.holiday,
            "footfall_multiplier": 1.0,
            "canteen_closed": True,
            "notes": "Canteen closed",
        },
    ]
    for offset in range(3):
        specs.append(
            {
                "event_date": anchor - timedelta(days=30 - offset),
                "name": "Mid-term Exams",
                "event_type": EventType.exam,
                "footfall_multiplier": 1.15,
                "canteen_closed": False,
                "notes": "Exam week - more students on campus",
            }
        )

    for spec in specs:
        db.add(CalendarEvent(created_by=created_by, **spec))
    db.commit()
    return len(specs)


def _seed_demo_sales(db: Session, anchor: date, days: int) -> int:
    if (db.scalar(select(func.count(DailySale.id))) or 0) > 0:
        return 0
    if days <= 0:
        return 0

    end = anchor - timedelta(days=1)
    start = end - timedelta(days=days - 1)

    items = {item.name: item for item in db.scalars(select(MenuItem))}
    base = {
        name: base_demand
        for name, _, _, _, base_demand in DEMO_ITEMS
        if name in items
    }
    admin = db.scalar(select(User).where(User.role == UserRole.admin))
    created_by = admin.id if admin else None

    events = list(
        db.scalars(
            select(CalendarEvent).where(
                CalendarEvent.event_date >= start,
                CalendarEvent.event_date <= end,
            )
        )
    )
    closed_dates = {event.event_date for event in events if event.canteen_closed}
    multiplier_by_date: dict[date, float] = {}
    for event in events:
        if not event.canteen_closed:
            multiplier_by_date[event.event_date] = multiplier_by_date.get(
                event.event_date, 1.0
            ) * float(event.footfall_multiplier)

    rng = random.Random(42)
    created = 0
    for offset in range(days):
        day = start + timedelta(days=offset)
        if day in closed_dates:
            continue
        weekday_factor = WEEKDAY_FACTORS[day.weekday()]
        event_multiplier = multiplier_by_date.get(day, 1.0)
        seasonal = 1.0 + 0.05 * (offset / max(days - 1, 1))

        for name, base_demand in base.items():
            projected = base_demand * weekday_factor * event_multiplier * seasonal
            demand = max(0, round(projected * rng.uniform(0.88, 1.12)))
            # Kitchen guesswork: prepared around projected demand with its own error.
            prepared = max(0, round(projected * rng.uniform(0.84, 1.14)))
            sold = min(demand, prepared)
            wasted = prepared - sold
            stockout = bool(prepared > 0 and sold >= prepared)
            db.add(
                DailySale(
                    item_id=items[name].id,
                    sale_date=day,
                    qty_prepared=prepared,
                    qty_sold=sold,
                    qty_wasted=wasted,
                    stockout_flag=stockout,
                    source=SalesSource.form,
                    created_by=created_by,
                )
            )
            created += 1
    db.commit()
    return created


def seed_all(
    db: Session,
    *,
    with_demo: bool = True,
    days: int = 60,
    anchor: date | None = None,
) -> dict:
    anchor = anchor or today()
    users_created = _seed_users(db)
    items_created = _seed_items(db)
    events_created = _seed_events(db, anchor)
    sales_created = _seed_demo_sales(db, anchor, days) if with_demo else 0

    has_models = (db.scalar(select(func.count(ModelVersion.id))) or 0) > 0
    if not has_models:
        model = retrain_baseline(db)
    else:
        model = db.scalar(
            select(ModelVersion).where(ModelVersion.is_active.is_(True))
        )

    target = anchor + timedelta(days=1)
    run = run_forecast_for_date(db, target)

    return {
        "users_created": users_created,
        "items_created": items_created,
        "events_created": events_created,
        "sales_created": sales_created,
        "model": model.version if model else run.model_version,
        "forecast_date": run.forecast_date.isoformat(),
        "forecast_items": run.items_forecast,
        "is_holiday_closed": run.is_holiday_closed,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the canteen demo database")
    parser.add_argument(
        "--reset", action="store_true", help="Drop and recreate all tables first"
    )
    parser.add_argument(
        "--no-demo", action="store_true", help="Skip generated demo sales"
    )
    parser.add_argument(
        "--days", type=int, default=60, help="Days of demo sales to generate"
    )
    args = parser.parse_args()

    if args.reset:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        summary = seed_all(db, with_demo=not args.no_demo, days=args.days)

    print("Seed complete:")
    for key, value in summary.items():
        print(f"  {key}: {value}")
    print("\nDemo logins (email / password / role):")
    for spec in DEMO_USERS:
        print(f"  {spec['email']} / {spec['password']} / {spec['role'].value}")


if __name__ == "__main__":
    main()
