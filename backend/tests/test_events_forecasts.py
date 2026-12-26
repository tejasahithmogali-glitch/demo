from datetime import date, timedelta

from app.models import DailySale, Forecast, ModelVersion, SalesSource


def _add_sales(db, item_id: int, end_date: date, days: int, qty: float) -> None:
    rows = []
    for offset in range(days):
        day = end_date - timedelta(days=days - 1 - offset)
        rows.append(
            DailySale(
                item_id=item_id,
                sale_date=day,
                qty_prepared=round(qty),
                qty_sold=round(qty),
                qty_wasted=0,
                stockout_flag=False,
                source=SalesSource.form,
            )
        )
    db.add_all(rows)
    db.commit()


def test_event_crud_and_multi_day_expansion(client, base_data, headers):
    target = date.today() + timedelta(days=2)
    payload = {
        "event_date": target.isoformat(),
        "end_date": (target + timedelta(days=2)).isoformat(),
        "name": "TechFest",
        "event_type": "festival",
        "footfall_multiplier": 1.4,
        "items": [{"item_id": base_data.dosa.id, "multiplier": 1.6}],
    }

    created = client.post("/events", json=payload, headers=headers["manager"])
    assert created.status_code == 201
    events = created.json()
    assert [event["event_date"] for event in events] == [
        target.isoformat(),
        (target + timedelta(days=1)).isoformat(),
        (target + timedelta(days=2)).isoformat(),
    ]
    assert all(event["footfall_multiplier"] == 1.4 for event in events)
    assert events[0]["items"] == [{"item_id": base_data.dosa.id, "multiplier": 1.6}]

    duplicate = client.post("/events", json=payload, headers=headers["manager"])
    assert duplicate.status_code == 409

    staff_payload = {
        "event_date": target.isoformat(),
        "name": "Staff Event",
        "footfall_multiplier": 1.1,
    }
    assert client.post("/events", json=staff_payload, headers=headers["staff"]).status_code == 403

    listed = client.get(
        f"/events?from={target.isoformat()}&to={(target + timedelta(days=1)).isoformat()}",
        headers=headers["staff"],
    ).json()
    assert len(listed) == 2

    event_id = events[0]["id"]
    patched = client.patch(
        f"/events/{event_id}",
        json={"name": "TechFest Day 1", "canteen_closed": True, "notes": "closed"},
        headers=headers["manager"],
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "TechFest Day 1"
    assert patched.json()["canteen_closed"] is True

    patched_items = client.patch(
        f"/events/{event_id}",
        json={"items": [{"item_id": base_data.chai.id, "multiplier": 1.2}]},
        headers=headers["manager"],
    )
    assert patched_items.json()["items"] == [
        {"item_id": base_data.chai.id, "multiplier": 1.2}
    ]

    deleted = client.delete(f"/events/{event_id}", headers=headers["manager"])
    assert deleted.status_code == 204
    remaining = client.get(
        f"/events?from={target.isoformat()}&to={target.isoformat()}",
        headers=headers["staff"],
    ).json()
    assert remaining == []

    bad_range = client.post(
        "/events",
        json={
            "event_date": target.isoformat(),
            "end_date": (target - timedelta(days=1)).isoformat(),
            "name": "Bad Range",
        },
        headers=headers["manager"],
    )
    assert bad_range.status_code == 422

    bad_item = client.post(
        "/events",
        json={
            "event_date": target.isoformat(),
            "name": "Bad Effect",
            "items": [{"item_id": 9999, "multiplier": 1.2}],
        },
        headers=headers["manager"],
    )
    assert bad_item.status_code == 404


def test_forecast_run_get_and_override(client, base_data, headers, db):
    tomorrow = date.today() + timedelta(days=1)
    end = date.today() - timedelta(days=1)
    for item in (base_data.dosa, base_data.chai):
        _add_sales(db, item.id, end, 21, 30)

    empty = client.get(f"/forecasts?date={tomorrow.isoformat()}", headers=headers["manager"])
    assert empty.status_code == 200
    assert empty.json()["items"] == []
    assert empty.json()["model_version"] is None
    assert empty.json()["generated_at"] is None

    run = client.post(f"/forecasts/run?date={tomorrow.isoformat()}", headers=headers["manager"])
    assert run.status_code == 200, run.text
    run_body = run.json()
    assert run_body["items_forecast"] == 2
    assert run_body["model_version"] == "baseline-v1"
    assert run_body["is_holiday_closed"] is False

    got = client.get(f"/forecasts?date={tomorrow.isoformat()}", headers=headers["staff"])
    assert got.status_code == 200
    body = got.json()
    assert body["model_version"] == "baseline-v1"
    assert body["events"] == []
    assert len(body["items"]) == 2

    dosa = next(item for item in body["items"] if item["item_id"] == base_data.dosa.id)
    assert dosa["p50_qty"] == 30.0
    assert dosa["p90_qty"] == 33.0
    assert dosa["p10_qty"] == 30.0
    assert dosa["recommended_prep_qty"] == 33
    assert dosa["final_prep_qty"] == 33
    assert dosa["drivers"]["weekday"] == ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[tomorrow.weekday()]
    assert dosa["drivers"]["basis"] == "same_weekday_avg"

    assert (
        client.post(
            f"/forecasts/run?date={tomorrow.isoformat()}", headers=headers["staff"]
        ).status_code
        == 403
    )

    overridden = client.patch(
        f"/forecasts/{dosa['id']}/override",
        json={"override_prep_qty": 45},
        headers=headers["manager"],
    )
    assert overridden.status_code == 200
    assert overridden.json()["override_prep_qty"] == 45
    assert overridden.json()["final_prep_qty"] == 45

    # Re-running keeps the manager's override.
    assert (
        client.post(
            f"/forecasts/run?date={tomorrow.isoformat()}", headers=headers["manager"]
        ).status_code
        == 200
    )
    rerun = client.get(f"/forecasts?date={tomorrow.isoformat()}", headers=headers["staff"]).json()
    dosa_rerun = next(item for item in rerun["items"] if item["item_id"] == base_data.dosa.id)
    assert dosa_rerun["override_prep_qty"] == 45
    assert dosa_rerun["final_prep_qty"] == 45
    assert dosa_rerun["recommended_prep_qty"] == 33

    cleared = client.patch(
        f"/forecasts/{dosa['id']}/override",
        json={"override_prep_qty": None},
        headers=headers["manager"],
    )
    assert cleared.json()["override_prep_qty"] is None
    assert cleared.json()["final_prep_qty"] == 33

    assert (
        client.patch(
            "/forecasts/9999/override",
            json={"override_prep_qty": 10},
            headers=headers["manager"],
        ).status_code
        == 404
    )

    past = (date.today() - timedelta(days=2)).isoformat()
    assert client.post(f"/forecasts/run?date={past}", headers=headers["manager"]).status_code == 422


def test_forecast_applies_event_multipliers_and_holiday_closure(client, base_data, headers, db):
    tomorrow = date.today() + timedelta(days=1)
    end = date.today() - timedelta(days=1)
    for item in (base_data.dosa, base_data.chai):
        _add_sales(db, item.id, end, 21, 30)

    event = client.post(
        "/events",
        json={
            "event_date": tomorrow.isoformat(),
            "name": "Campus Fest",
            "event_type": "festival",
            "footfall_multiplier": 1.5,
        },
        headers=headers["manager"],
    )
    assert event.status_code == 201

    assert (
        client.post(
            f"/forecasts/run?date={tomorrow.isoformat()}", headers=headers["manager"]
        ).status_code
        == 200
    )
    body = client.get(f"/forecasts?date={tomorrow.isoformat()}", headers=headers["staff"]).json()
    assert body["events"][0]["name"] == "Campus Fest"
    dosa = next(item for item in body["items"] if item["item_id"] == base_data.dosa.id)
    assert dosa["p50_qty"] == 45.0
    assert dosa["p90_qty"] == 49.5
    assert dosa["recommended_prep_qty"] == 50
    assert dosa["drivers"]["event_multiplier"] == 1.5

    # Next day: item-specific override for dosa, global multiplier for chai.
    day_after = tomorrow + timedelta(days=1)
    ev2 = client.post(
        "/events",
        json={
            "event_date": day_after.isoformat(),
            "name": "Snack Mela",
            "footfall_multiplier": 1.2,
            "items": [{"item_id": base_data.dosa.id, "multiplier": 2.0}],
        },
        headers=headers["manager"],
    )
    assert ev2.status_code == 201
    assert (
        client.post(
            f"/forecasts/run?date={day_after.isoformat()}", headers=headers["manager"]
        ).status_code
        == 200
    )
    body2 = client.get(f"/forecasts?date={day_after.isoformat()}", headers=headers["staff"]).json()
    dosa2 = next(item for item in body2["items"] if item["item_id"] == base_data.dosa.id)
    chai2 = next(item for item in body2["items"] if item["item_id"] == base_data.chai.id)
    assert dosa2["p50_qty"] == 60.0
    assert dosa2["recommended_prep_qty"] == 66
    assert chai2["p50_qty"] == 36.0
    assert chai2["recommended_prep_qty"] == 40

    # Closed holiday overrides everything to zero.
    closed_day = tomorrow + timedelta(days=2)
    ev3 = client.post(
        "/events",
        json={
            "event_date": closed_day.isoformat(),
            "name": "Holiday",
            "event_type": "holiday",
            "canteen_closed": True,
        },
        headers=headers["manager"],
    )
    assert ev3.status_code == 201
    run3 = client.post(
        f"/forecasts/run?date={closed_day.isoformat()}", headers=headers["manager"]
    )
    assert run3.json()["is_holiday_closed"] is True
    body3 = client.get(f"/forecasts?date={closed_day.isoformat()}", headers=headers["staff"]).json()
    assert body3["is_holiday_closed"] is True
    for item in body3["items"]:
        assert item["p50_qty"] == 0.0
        assert item["recommended_prep_qty"] == 0
        assert item["drivers"]["holiday_closed"] is True


def test_retrain_and_models_registry(client, base_data, headers, db):
    end = date.today() - timedelta(days=1)
    for item in (base_data.dosa, base_data.chai):
        _add_sales(db, item.id, end, 21, 30)

    assert client.post("/models/retrain", headers=headers["manager"]).status_code == 403

    first = client.post("/models/retrain", headers=headers["admin"])
    assert first.status_code == 200, first.text
    data = first.json()
    assert data["version"] == "baseline-v1"
    assert data["algorithm"] == "weekday_ma_4w_x_event"
    assert data["is_active"] is True
    assert data["metrics"]["n"] > 0
    assert data["metrics"]["smape"] is not None

    second = client.post("/models/retrain", headers=headers["admin"]).json()
    assert second["version"] == "baseline-v2"

    listed = client.get("/models", headers=headers["admin"]).json()
    assert [model["version"] for model in listed] == ["baseline-v2", "baseline-v1"]
    assert listed[0]["is_active"] is True and listed[1]["is_active"] is False
    assert client.get("/models", headers=headers["staff"]).status_code == 403


def test_dashboard_summary(client, base_data, headers, db):
    today = date.today()
    yesterday = today - timedelta(days=1)
    two_days_ago = today - timedelta(days=2)

    db.add_all(
        [
            DailySale(
                item_id=base_data.dosa.id,
                sale_date=yesterday,
                qty_prepared=50,
                qty_sold=40,
                qty_wasted=10,
                stockout_flag=False,
                source=SalesSource.form,
            ),
            DailySale(
                item_id=base_data.dosa.id,
                sale_date=two_days_ago,
                qty_prepared=40,
                qty_sold=40,
                qty_wasted=0,
                stockout_flag=True,
                source=SalesSource.form,
            ),
            DailySale(
                item_id=base_data.chai.id,
                sale_date=yesterday,
                qty_prepared=30,
                qty_sold=25,
                qty_wasted=5,
                stockout_flag=False,
                source=SalesSource.form,
            ),
        ]
    )
    model = ModelVersion(version="test-model", algorithm="test", is_active=True)
    db.add(model)
    db.flush()
    db.add(
        Forecast(
            item_id=base_data.dosa.id,
            forecast_date=yesterday,
            model_version_id=model.id,
            p10_qty=32,
            p50_qty=36,
            p90_qty=45,
            recommended_prep_qty=45,
            drivers={},
        )
    )
    db.commit()

    response = client.get(
        f"/dashboard/summary?from={two_days_ago.isoformat()}&to={today.isoformat()}",
        headers=headers["staff"],
    )
    assert response.status_code == 200
    summary = response.json()
    assert summary["total_records"] == 3
    assert summary["total_prepared"] == 120
    assert summary["total_sold"] == 105
    assert summary["total_wasted"] == 15
    assert summary["waste_pct"] == 12.5
    assert summary["stockout_rate"] == 33.33
    assert summary["top_wasted_items"][0]["item_name"] == "Masala Dosa"
    assert summary["top_wasted_items"][0]["qty_wasted"] == 10
    assert summary["top_wasted_items"][1]["item_name"] == "Masala Chai"
    assert summary["top_wasted_items"][1]["qty_wasted"] == 5

    forecast_metrics = summary["forecast"]
    assert forecast_metrics["evaluated_pairs"] == 1
    assert forecast_metrics["mae"] == 4.0
    assert forecast_metrics["wmae"] == 4.0
    assert forecast_metrics["smape"] == 10.53
    assert forecast_metrics["bias_pct"] == -10.0

    empty = client.get(
        "/dashboard/summary?from=2020-01-01&to=2020-01-02", headers=headers["staff"]
    ).json()
    assert empty["total_records"] == 0
    assert empty["waste_pct"] is None and empty["stockout_rate"] is None
    assert empty["forecast"]["evaluated_pairs"] == 0
    assert empty["top_wasted_items"] == []

    bad_range = client.get(
        f"/dashboard/summary?from={today.isoformat()}&to={two_days_ago.isoformat()}",
        headers=headers["staff"],
    )
    assert bad_range.status_code == 422
