"""Daily sales: form entry, CSV import, history listing."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, File, Query, Response, UploadFile, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import InvalidInputError
from app.models import DailySale, MenuItem
from app.schemas import SaleCreate, SaleOut, SalesImportResult
from app.services.ingestion import import_sales_csv, upsert_sale_from_form

router = APIRouter(prefix="/sales", tags=["sales"])


def _sale_to_out(sale: DailySale, item_name: str) -> SaleOut:
    return SaleOut(
        id=sale.id,
        item_id=sale.item_id,
        item_name=item_name,
        sale_date=sale.sale_date,
        qty_prepared=sale.qty_prepared,
        qty_sold=sale.qty_sold,
        qty_wasted=sale.qty_wasted,
        stockout_flag=sale.stockout_flag,
        source=sale.source,
        batch_id=sale.batch_id,
        created_by=sale.created_by,
        created_at=sale.created_at,
        updated_at=sale.updated_at,
    )


@router.post("", response_model=SaleOut)
def record_sale(
    payload: SaleCreate, response: Response, db: DbSession, user: CurrentUser
) -> SaleOut:
    sale, item_name, created = upsert_sale_from_form(db, payload, user)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return _sale_to_out(sale, item_name)


@router.post("/import", response_model=SalesImportResult)
def import_sales(
    file: Annotated[UploadFile, File(description="CSV file of daily sales")],
    db: DbSession,
    user: CurrentUser,
) -> SalesImportResult:
    filename = file.filename or "upload.csv"
    if not filename.lower().endswith(".csv"):
        raise InvalidInputError("Only .csv files are accepted")
    content = file.file.read()
    return import_sales_csv(db, content=content, filename=filename, user=user)


@router.get("", response_model=list[SaleOut])
def list_sales(
    db: DbSession,
    _: CurrentUser,
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
    item_id: int | None = Query(None, gt=0),
    limit: int = Query(500, ge=1, le=5000),
) -> list[SaleOut]:
    if from_date is not None and to_date is not None and from_date > to_date:
        raise InvalidInputError("'from' must be on or before 'to'")

    stmt = (
        select(DailySale, MenuItem.name)
        .join(MenuItem, DailySale.item_id == MenuItem.id)
        .order_by(DailySale.sale_date.desc(), DailySale.item_id)
        .limit(limit)
    )
    if from_date is not None:
        stmt = stmt.where(DailySale.sale_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(DailySale.sale_date <= to_date)
    if item_id is not None:
        stmt = stmt.where(DailySale.item_id == item_id)

    rows = db.execute(stmt).all()
    return [_sale_to_out(sale, item_name) for sale, item_name in rows]
