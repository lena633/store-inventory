from pathlib import Path

from fastapi.testclient import TestClient

from store_inventory.main import create_app


def test_full_api_and_web_workflow(tmp_path: Path) -> None:
    db_path = tmp_path / "web_e2e.db"
    app = create_app(f"sqlite+aiosqlite:///{db_path.as_posix()}", seed_demo_data=True)

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        home = client.get("/")
        assert home.status_code == 200
        assert "MILK-001" in home.text

        catalog_resp = client.get("/api/v1/products", params={"limit": 50})
        assert catalog_resp.status_code == 200
        assert catalog_resp.json()["total"] == 25

        created_resp = client.post(
            "/api/v1/products",
            json={
                "sku": "NEW-777",
                "name": "Сік яблучний 1л",
                "category": "Напої",
                "purchase_price": "25.00",
                "sale_price": "38.00",
                "stock_qty": 15,
                "supplier_name": "ТОВ Садочок",
            },
        )
        assert created_resp.status_code == 201
        product_id = created_resp.json()["id"]

        dup_resp = client.post(
            "/api/v1/products",
            json={
                "sku": "NEW-777",
                "name": "Сік яблучний 1л",
                "category": "Напої",
                "purchase_price": "25.00",
                "sale_price": "38.00",
                "stock_qty": 15,
                "supplier_name": "ТОВ Садочок",
            },
        )
        assert dup_resp.status_code == 409
        assert dup_resp.headers["content-type"].startswith("application/problem+json")

        csv_bytes = (
            "sku,name,category,purchase_price,quantity,supplier_name\n"
            "NEW-777,Сік яблучний 1л,Напої,26.00,10,ТОВ Садочок\n"
            "TEA-900,Чай зелений 100г,Чай та кава,40.00,12,ТОВ Чайний Дім\n"
        ).encode()
        imp_resp = client.post(
            "/api/v1/imports/prices",
            files={"file": ("price.csv", csv_bytes, "text/csv")},
            data={"default_supplier": "ТОВ Садочок"},
        )
        assert imp_resp.status_code == 200
        assert imp_resp.json() == {"processed": 2, "created": 1, "updated": 1, "rejected": 0}

        sale_payload = {"lines": [{"product_id": product_id, "quantity": 5}]}
        sale_resp = client.post(
            "/api/v1/sales",
            json=sale_payload,
            headers={"Idempotency-Key": "e2e-receipt-001"},
        )
        assert sale_resp.status_code == 201
        assert sale_resp.json()["total_amount"] == "190.00"

        replay_resp = client.post(
            "/api/v1/sales",
            json=sale_payload,
            headers={"Idempotency-Key": "e2e-receipt-001"},
        )
        assert replay_resp.status_code == 201
        assert replay_resp.json()["id"] == sale_resp.json()["id"]

        check_prod = client.get(f"/api/v1/products/{product_id}")
        assert check_prod.json()["stock_qty"] == 20

        pos_html = client.get("/pos")
        assert pos_html.status_code == 200
        assert "Оформити продаж покупцю" in pos_html.text
