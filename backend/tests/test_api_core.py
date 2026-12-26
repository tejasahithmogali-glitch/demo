from datetime import date, timedelta

from sqlalchemy import select

from app.models import DailySale, IngestionBatch


def test_health_and_login_errors(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.post("/auth/login", json={"email": "nobody@test.local", "password": "x"}).status_code == 401


def test_login_and_role_guards(client, base_data, headers):
    bad = client.post("/auth/login", json={"email": "manager@test.local", "password": "wrong"})
    assert bad.status_code == 401

    me = client.get("/auth/me", headers=headers["staff"])
    assert me.status_code == 200 and me.json()["role"] == "staff"

    assert client.get("/items").status_code == 401
    assert client.get("/items", headers={"Authorization": "Bearer not-a-token"}).status_code == 401

    denied = client.post(
        "/items", json={"name": "X", "category": "snack"}, headers=headers["staff"]
    )
    assert denied.status_code == 403


def test_item_crud(client, headers):
    create = client.post(
        "/items",
        json={"name": "Samosa", "category": "snack", "unit": "piece", "shelf_life_days": 2},
        headers=headers["manager"],
    )
    assert create.status_code == 201
    item = create.json()
    item_id = item["id"]

    duplicate = client.post(
        "/items", json={"name": "  samosa  ", "category": "snack"}, headers=headers["manager"]
    )
    assert duplicate.status_code == 409

    listed = client.get("/items", headers=headers["staff"]).json()
    assert len(listed) == 3

    patched = client.patch(
        f"/items/{item_id}",
        json={"shelf_life_days": 5, "category": "snacks"},
        headers=headers["manager"],
    )
    assert patched.status_code == 200
    assert patched.json()["shelf_life_days"] == 5 and patched.json()["category"] == "snacks"

    conflict = client.patch(
        f"/items/{item_id}", json={"name": "masala dosa"}, headers=headers["manager"]
    )
    assert conflict.status_code == 409

    deleted = client.delete(f"/items/{item_id}", headers=headers["manager"])
    assert deleted.status_code == 204

    active = client.get("/items", headers=headers["staff"]).json()
    assert all(row["id"] != item_id for row in active)
    all_items = client.get("/items?include_inactive=true", headers=headers["staff"]).json()
    assert any(row["id"] == item_id and row["is_active"] is False for row in all_items)

    assert (
        client.patch("/items/9999", json={"unit": "cup"}, headers=headers["manager"]).status_code
        == 404
    )


def test_sales_form_upsert_and_validation(client, base_data, headers):
    sale_date = (date.today() - timedelta(days=1)).isoformat()

    first = client.post(
        "/sales",
        json={
            "item_id": base_data.dosa.id,
            "sale_date": sale_date,
            "qty_prepared": 10,
            "qty_sold": 8,
        },
        headers=headers["staff"],
    )
    assert first.status_code == 201
    body = first.json()
    assert body["item_name"] == "Masala Dosa"
    assert body["qty_wasted"] == 2
    assert body["stockout_flag"] is False
    assert body["source"] == "form"
    sale_id = body["id"]

    second = client.post(
        "/sales",
        json={
            "item_id": base_data.dosa.id,
            "sale_date": sale_date,
            "qty_prepared": 10,
            "qty_sold": 10,
        },
        headers=headers["staff"],
    )
    assert second.status_code == 200
    updated = second.json()
    assert updated["id"] == sale_id
    assert updated["qty_wasted"] == 0 and updated["stockout_flag"] is True

    listed = client.get(
        f"/sales?from={sale_date}&to={sale_date}", headers=headers["staff"]
    ).json()
    assert len(listed) == 1 and listed[0]["qty_sold"] == 10

    future = (date.today() + timedelta(days=1)).isoformat()
    assert (
        client.post(
            "/sales",
            json={"item_id": base_data.dosa.id, "sale_date": future, "qty_sold": 1},
            headers=headers["staff"],
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/sales",
            json={
                "item_id": base_data.dosa.id,
                "sale_date": sale_date,
                "qty_prepared": 5,
                "qty_sold": 7,
            },
            headers=headers["staff"],
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/sales",
            json={
                "item_id": base_data.dosa.id,
                "sale_date": sale_date,
                "qty_prepared": 10,
                "qty_sold": 5,
                "qty_wasted": 3,
            },
            headers=headers["staff"],
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/sales",
            json={"item_id": 9999, "sale_date": sale_date, "qty_sold": 1},
            headers=headers["staff"],
        ).status_code
        == 404
    )

    chai = client.post(
        "/sales",
        json={"item_id": base_data.chai.id, "sale_date": sale_date, "qty_sold": 5},
        headers=headers["staff"],
    )
    assert chai.status_code == 201
    chai_body = chai.json()
    assert chai_body["qty_prepared"] is None
    assert chai_body["qty_wasted"] is None
    assert chai_body["stockout_flag"] is False


def test_csv_import_validation_and_idempotency(client, base_data, headers, db):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    lines = [
        "sale_date,item_name,category,unit,qty_prepared,qty_sold,qty_wasted,stockout_flag,notes",
        f"{yesterday},masala dosa,breakfast,plate,10,8,,,regular day",
        f"{yesterday},Masala Chai,beverage,cup,20,20,0,true,",
        f"{yesterday},Unknown Item,snack,piece,10,5,,,",
        "2026-13-40,Masala Dosa,breakfast,plate,10,5,,,",
        f"{tomorrow},Masala Dosa,breakfast,plate,10,5,,,",
        f"{yesterday},Masala Chai,beverage,cup,20,18,,,",
        f"{yesterday},Masala Dosa,breakfast,plate,5,7,,,",
    ]
    csv_text = "\n".join(lines) + "\n"

    response = client.post(
        "/sales/import",
        files={"file": ("sales.csv", csv_text, "text/csv")},
        headers=headers["staff"],
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["inserted_rows"] == 2
    assert result["updated_rows"] == 0
    assert result["failed_rows"] == 5
    assert result["total_rows"] == 7

    errors = {error["row"]: error["error"] for error in result["errors"]}
    assert set(errors) == {4, 5, 6, 7, 8}
    assert "unknown item" in errors[4]
    assert "YYYY-MM-DD" in errors[5]
    assert "future" in errors[6]
    assert "duplicate of row 3" in errors[7]
    assert "cannot exceed" in errors[8]

    dosa_sale = db.scalar(
        select(DailySale).where(
            DailySale.item_id == base_data.dosa.id,
            DailySale.sale_date == date.fromisoformat(yesterday),
        )
    )
    assert dosa_sale is not None
    assert dosa_sale.qty_wasted == 2 and dosa_sale.source.value == "csv"
    assert dosa_sale.batch_id == result["batch_id"]

    chai_sale = db.scalar(
        select(DailySale).where(
            DailySale.item_id == base_data.chai.id,
            DailySale.sale_date == date.fromisoformat(yesterday),
        )
    )
    assert chai_sale is not None and chai_sale.stockout_flag is True

    batches = list(db.scalars(select(IngestionBatch).order_by(IngestionBatch.id)))
    assert len(batches) == 1
    assert batches[0].status.value == "completed" and batches[0].failed_rows == 5

    # Re-uploading the same item/date updates instead of duplicating.
    update_csv = (
        "sale_date,item_name,qty_prepared,qty_sold\n"
        f"{yesterday},Masala Dosa,12,11\n"
    )
    second = client.post(
        "/sales/import",
        files={"file": ("sales_v2.csv", update_csv, "text/csv")},
        headers=headers["staff"],
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["inserted_rows"] == 0
    assert second_body["updated_rows"] == 1
    assert second_body["failed_rows"] == 0
    db.expire_all()
    dosa_sale = db.scalar(
        select(DailySale).where(
            DailySale.item_id == base_data.dosa.id,
            DailySale.sale_date == date.fromisoformat(yesterday),
        )
    )
    assert dosa_sale.qty_sold == 11 and dosa_sale.qty_wasted == 1

    # Fatal CSV errors return 422 and leave a failed batch for audit.
    missing_col = client.post(
        "/sales/import",
        files={
            "file": (
                "bad.csv",
                "sale_date,item_name\n2026-01-01,Masala Dosa\n",
                "text/csv",
            )
        },
        headers=headers["staff"],
    )
    assert missing_col.status_code == 422
    assert "qty_sold" in missing_col.json()["detail"]

    failed_batch = db.scalar(select(IngestionBatch).order_by(IngestionBatch.id.desc()))
    assert failed_batch.status.value == "failed"
    assert failed_batch.error_report[0]["error"] == "Missing required column(s): qty_sold"

    wrong_ext = client.post(
        "/sales/import",
        files={"file": ("sales.txt", "a,b\n1,2\n", "text/plain")},
        headers=headers["staff"],
    )
    assert wrong_ext.status_code == 422

    empty = client.post(
        "/sales/import",
        files={"file": ("empty.csv", "   \n", "text/csv")},
        headers=headers["staff"],
    )
    assert empty.status_code == 422
