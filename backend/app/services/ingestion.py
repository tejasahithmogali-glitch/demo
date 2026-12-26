"""Sales ingestion: single form entries and CSV imports (validation + idempotent upsert)."""

from __future__ import annotations

import csv
import io
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import InvalidInputError, NotFoundError
from app.core.time import today as current_today
from app.core.time import utcnow
from app.models import (
    BatchStatus,
    DailySale,
    IngestionBatch,
    MenuItem,
    SalesSource,
    User,
)
from app.schemas import RowError, SaleCreate, SalesImportResult

REQUIRED_COLUMNS = {"sale_date", "item_name", "qty_sold"}
TRUE_VALUES = {"true", "1", "yes", "y", "t"}
FALSE_VALUES = {"false", "0", "no", "n", "f", ""}


def normalize_name(name: str) -> str:
    """Case/whitespace-insensitive key for matching item names."""
    return " ".join(name.split()).casefold()


def _clean_cell(value: object) -> str:
    return "" if value is None else str(value).strip()


def _parse_int(raw: object, field: str, *, required: bool = False) -> int | None:
    text = _clean_cell(raw)
    if text == "":
        if required:
            raise ValueError(f"{field} is required")
        return None
    digits = text[1:] if text.startswith("+") else text
    if digits.startswith("-"):
        digits = digits[1:]
    if not digits.isdigit():
        raise ValueError(f"{field} must be a whole number, got '{text}'")
    value = int(text)
    if value < 0:
        raise ValueError(f"{field} cannot be negative")
    return value


def _parse_bool(raw: object, field: str) -> bool:
    text = _clean_cell(raw).lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    raise ValueError(f"{field} must be true/false, got '{text}'")


def _parse_sale_date(raw: object) -> date:
    text = _clean_cell(raw)
    if not text:
        raise ValueError("sale_date is required")
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"sale_date must be YYYY-MM-DD, got '{text}'") from None
    if parsed > current_today():
        raise ValueError(f"sale_date {parsed.isoformat()} is in the future")
    return parsed


def _validate_csv_row(
    row: dict[str, str], items: dict[str, MenuItem]
) -> dict:
    item_name = _clean_cell(row.get("item_name"))
    if not item_name:
        raise ValueError("item_name is required")
    item = items.get(normalize_name(item_name))
    if item is None:
        raise ValueError(f"unknown item '{item_name}'")

    sale_date = _parse_sale_date(row.get("sale_date"))
    qty_sold = _parse_int(row.get("qty_sold"), "qty_sold", required=True)
    qty_prepared = _parse_int(row.get("qty_prepared"), "qty_prepared")
    qty_wasted = _parse_int(row.get("qty_wasted"), "qty_wasted")

    if qty_prepared is not None and qty_wasted is None:
        if qty_sold > qty_prepared:
            raise ValueError("qty_sold cannot exceed qty_prepared")
        qty_wasted = qty_prepared - qty_sold
    elif qty_prepared is None and qty_wasted is not None:
        qty_prepared = qty_sold + qty_wasted

    if (
        qty_prepared is not None
        and qty_wasted is not None
        and qty_sold + qty_wasted != qty_prepared
    ):
        raise ValueError("qty_sold + qty_wasted must equal qty_prepared")

    raw_flag = _clean_cell(row.get("stockout_flag"))
    if raw_flag == "":
        stockout = bool(qty_prepared is not None and qty_prepared > 0 and qty_sold >= qty_prepared)
    else:
        stockout = _parse_bool(raw_flag, "stockout_flag")

    return {
        "item_id": item.id,
        "sale_date": sale_date,
        "qty_prepared": qty_prepared,
        "qty_sold": qty_sold,
        "qty_wasted": qty_wasted,
        "stockout_flag": stockout,
    }


def upsert_sale_from_form(
    db: Session, payload: SaleCreate, user: User
) -> tuple[DailySale, str, bool]:
    """Create or update one item-day sale from the form. Returns (sale, item_name, created)."""
    item = db.get(MenuItem, payload.item_id)
    if item is None:
        raise NotFoundError(f"Menu item {payload.item_id} not found")
    if not item.is_active:
        raise InvalidInputError(f"Menu item '{item.name}' is inactive")

    prepared, sold, wasted, stockout = payload.normalized()

    existing = db.scalar(
        select(DailySale).where(
            DailySale.item_id == item.id, DailySale.sale_date == payload.sale_date
        )
    )
    created = existing is None
    if existing is None:
        sale = DailySale(
            item_id=item.id,
            sale_date=payload.sale_date,
            qty_prepared=prepared,
            qty_sold=sold,
            qty_wasted=wasted,
            stockout_flag=stockout,
            source=SalesSource.form,
            created_by=user.id,
        )
        db.add(sale)
    else:
        sale = existing
        sale.qty_prepared = prepared
        sale.qty_sold = sold
        sale.qty_wasted = wasted
        sale.stockout_flag = stockout
        sale.source = SalesSource.form
        sale.updated_at = utcnow()

    db.commit()
    db.refresh(sale)
    return sale, item.name, created


def import_sales_csv(
    db: Session, *, content: bytes, filename: str, user: User
) -> SalesImportResult:
    """Parse a CSV of daily sales, upsert valid rows, and report bad rows.

    Valid rows are saved even if other rows fail (partial success). Fatal
    problems (missing columns, bad encoding, too large) fail the whole batch.
    """
    settings = get_settings()
    if len(content) > settings.csv_max_bytes:
        raise InvalidInputError(
            f"CSV file exceeds the {settings.csv_max_bytes // (1024 * 1024)} MB limit"
        )
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidInputError("CSV file must be UTF-8 encoded") from None
    if not text.strip():
        raise InvalidInputError("CSV file is empty")

    batch = IngestionBatch(
        filename=filename, uploaded_by=user.id, status=BatchStatus.processing
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    batch_id = batch.id

    errors: list[RowError] = []
    inserted = updated = failed = 0

    try:
        reader = csv.DictReader(io.StringIO(text))
        if reader.fieldnames is None:
            raise InvalidInputError("CSV file has no header row")
        headers = [normalize_name(header or "") for header in reader.fieldnames]
        missing = sorted(REQUIRED_COLUMNS - set(headers))
        if missing:
            raise InvalidInputError(f"Missing required column(s): {', '.join(missing)}")

        items = {
            normalize_name(item.name): item for item in db.scalars(select(MenuItem))
        }
        seen: dict[tuple[int, date], int] = {}
        data_rows = 0

        for raw in reader:
            row_number = reader.line_num
            normalized = {
                normalize_name(key): value
                for key, value in raw.items()
                if key is not None
            }
            if not any(_clean_cell(value) for value in normalized.values()):
                continue

            data_rows += 1
            if data_rows > settings.csv_max_rows:
                raise InvalidInputError(
                    f"CSV exceeds the maximum of {settings.csv_max_rows} data rows"
                )

            try:
                cleaned = _validate_csv_row(normalized, items)
                key = (cleaned["item_id"], cleaned["sale_date"])
                if key in seen:
                    raise ValueError(
                        f"duplicate of row {seen[key]} for '{_clean_cell(normalized.get('item_name'))}' "
                        f"on {cleaned['sale_date'].isoformat()}"
                    )
                seen[key] = row_number
            except ValueError as exc:
                failed += 1
                errors.append(RowError(row=row_number, error=str(exc)))
                continue

            existing = db.scalar(
                select(DailySale).where(
                    DailySale.item_id == cleaned["item_id"],
                    DailySale.sale_date == cleaned["sale_date"],
                )
            )
            if existing is None:
                db.add(
                    DailySale(
                        **cleaned,
                        source=SalesSource.csv,
                        batch_id=batch_id,
                        created_by=user.id,
                    )
                )
                inserted += 1
            else:
                existing.qty_prepared = cleaned["qty_prepared"]
                existing.qty_sold = cleaned["qty_sold"]
                existing.qty_wasted = cleaned["qty_wasted"]
                existing.stockout_flag = cleaned["stockout_flag"]
                existing.source = SalesSource.csv
                existing.batch_id = batch_id
                existing.updated_at = utcnow()
                updated += 1

        batch = db.get(IngestionBatch, batch_id)
        assert batch is not None
        batch.total_rows = inserted + updated + failed
        batch.inserted_rows = inserted
        batch.updated_rows = updated
        batch.failed_rows = failed
        batch.status = BatchStatus.completed
        batch.error_report = [error.model_dump() for error in errors] or None
        db.commit()
    except Exception as exc:
        db.rollback()
        failed_batch = db.get(IngestionBatch, batch_id)
        if failed_batch is not None:
            failed_batch.status = BatchStatus.failed
            failed_batch.error_report = [{"row": 0, "error": str(exc)}]
            db.commit()
        if isinstance(exc, InvalidInputError):
            raise
        if isinstance(exc, ValueError):
            raise InvalidInputError(str(exc)) from exc
        raise

    return SalesImportResult(
        batch_id=batch_id,
        filename=filename,
        status=batch.status.value,
        total_rows=batch.total_rows,
        inserted_rows=inserted,
        updated_rows=updated,
        failed_rows=failed,
        errors=errors,
    )
