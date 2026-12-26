"""Dashboard aggregates: waste %, stockout rate, forecast accuracy, top wasted items."""

from __future__ import annotations

from datetime import date
from statistics import fmean

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DailySale, Forecast, MenuItem
from app.schemas import DashboardSummary, ForecastMetrics, TopWastedItem


def _forecast_metrics(rows) -> ForecastMetrics:
    pairs = [(float(forecast.p50_qty), float(sale.qty_sold)) for forecast, sale in rows]
    n = len(pairs)
    if n == 0:
        return ForecastMetrics(
            evaluated_pairs=0, mae=None, wmae=None, smape=None, bias_pct=None
        )

    abs_errors = [abs(pred - actual) for pred, actual in pairs]
    total_actual = sum(actual for _, actual in pairs)

    mae = fmean(abs_errors)
    wmae = (
        sum(err * actual for err, (_, actual) in zip(abs_errors, pairs)) / total_actual
        if total_actual > 0
        else None
    )
    smape_terms = [
        2 * abs(pred - actual) / (abs(pred) + abs(actual))
        for pred, actual in pairs
        if (abs(pred) + abs(actual)) > 0
    ]
    smape = fmean(smape_terms) * 100 if smape_terms else None
    bias_pct = (
        sum(pred - actual for pred, actual in pairs) / total_actual * 100
        if total_actual > 0
        else None
    )

    return ForecastMetrics(
        evaluated_pairs=n,
        mae=round(mae, 2),
        wmae=round(wmae, 2) if wmae is not None else None,
        smape=round(smape, 2) if smape is not None else None,
        bias_pct=round(bias_pct, 2) if bias_pct is not None else None,
    )


def get_dashboard_summary(
    db: Session, from_date: date, to_date: date
) -> DashboardSummary:
    sales_rows = db.execute(
        select(DailySale, MenuItem.name)
        .join(MenuItem, DailySale.item_id == MenuItem.id)
        .where(DailySale.sale_date >= from_date, DailySale.sale_date <= to_date)
    ).all()

    total_records = len(sales_rows)
    total_prepared = sum(
        sale.qty_prepared for sale, _ in sales_rows if sale.qty_prepared is not None
    )
    total_sold = sum(sale.qty_sold for sale, _ in sales_rows)
    total_wasted = sum(sale.qty_wasted or 0 for sale, _ in sales_rows)
    waste_pct = round(total_wasted / total_prepared * 100, 2) if total_prepared > 0 else None
    stockout_rate = (
        round(sum(1 for sale, _ in sales_rows if sale.stockout_flag) / total_records * 100, 2)
        if total_records
        else None
    )

    per_item: dict[int, dict] = {}
    for sale, item_name in sales_rows:
        bucket = per_item.setdefault(
            sale.item_id,
            {"item_name": item_name, "qty_prepared": 0, "qty_wasted": 0},
        )
        bucket["qty_prepared"] += sale.qty_prepared or 0
        bucket["qty_wasted"] += sale.qty_wasted or 0

    top_wasted: list[TopWastedItem] = []
    for item_id, bucket in per_item.items():
        if bucket["qty_wasted"] <= 0:
            continue
        item_waste_pct = (
            round(bucket["qty_wasted"] / bucket["qty_prepared"] * 100, 2)
            if bucket["qty_prepared"] > 0
            else None
        )
        top_wasted.append(
            TopWastedItem(
                item_id=item_id,
                item_name=bucket["item_name"],
                qty_prepared=bucket["qty_prepared"],
                qty_wasted=bucket["qty_wasted"],
                waste_pct=item_waste_pct,
            )
        )
    top_wasted.sort(key=lambda row: (-row.qty_wasted, row.item_name))

    forecast_rows = db.execute(
        select(Forecast, DailySale)
        .join(
            DailySale,
            (DailySale.item_id == Forecast.item_id)
            & (DailySale.sale_date == Forecast.forecast_date),
        )
        .where(
            Forecast.forecast_date >= from_date,
            Forecast.forecast_date <= to_date,
        )
    ).all()

    return DashboardSummary(
        from_date=from_date,
        to_date=to_date,
        total_records=total_records,
        total_prepared=total_prepared,
        total_sold=total_sold,
        total_wasted=total_wasted,
        waste_pct=waste_pct,
        stockout_rate=stockout_rate,
        forecast=_forecast_metrics(forecast_rows),
        top_wasted_items=top_wasted[:5],
    )
