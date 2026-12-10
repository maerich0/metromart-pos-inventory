"""Live end-to-end integration tests against the actual Inventory (System A) and POS (System B) services."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
PYTHON = sys.executable
INV_URL = "http://127.0.0.1:8001"
POS_URL = "http://127.0.0.1:8002"
API_KEY = "metromart-pos-secret-key"


def wait_for_health(url: str, timeout: float = 10.0) -> None:
    """Poll a service's /api/health endpoint until it responds 200 OK."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(f"{url}/api/health", timeout=1.0)
            if r.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Service at {url} did not become healthy within {timeout}s.")


def start_service(module: str, port: int) -> subprocess.Popen:
    """Start a real uvicorn service process using the project's actual database."""
    proc = subprocess.Popen(
        [PYTHON, "-m", "uvicorn", module, "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_for_health(f"http://127.0.0.1:{port}")
    return proc


@pytest.fixture(scope="module")
def live_services():
    """Launch both real services (using inventory.db and pos.db) for live HTTP testing."""
    inv_proc = start_service("inventory_service.app:app", 8001)
    pos_proc = start_service("pos_service.app:app", 8002)
    state = {"inv_proc": inv_proc, "pos_proc": pos_proc}
    try:
        yield state
    finally:
        for key in ("pos_proc", "inv_proc"):
            proc = state.get(key)
            if proc and proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)


def test_health_and_catalog_sync(live_services):
    inv_health = httpx.get(f"{INV_URL}/api/health", timeout=5.0).json()
    assert inv_health["status"] == "ok"
    assert inv_health["database"] == "inventory.db"
    assert inv_health["product_count"] >= 10

    pos_health = httpx.get(f"{POS_URL}/api/health", timeout=5.0).json()
    assert pos_health["status"] == "ok"
    assert pos_health["database"] == "pos.db"
    assert pos_health["inventory_connection"] == "connected"

    catalog = httpx.get(f"{POS_URL}/api/catalog", timeout=5.0).json()
    assert len(catalog["products"]) >= 10


def test_api_key_required_for_stock_deduction(live_services):
    resp = httpx.post(
        f"{INV_URL}/api/stock/deduct",
        json={"reference_id": "UNAUTH-1", "items": [{"sku": "BEV-001", "quantity": 1}]},
        timeout=15.0,
    )
    assert resp.status_code == 401

    resp_bad = httpx.post(
        f"{INV_URL}/api/stock/deduct",
        headers={"X-API-Key": "wrong-key"},
        json={"reference_id": "UNAUTH-2", "items": [{"sku": "BEV-001", "quantity": 1}]},
        timeout=15.0,
    )
    assert resp_bad.status_code == 401


def test_checkout_deducts_stock_and_records_movement(live_services):
    before = {p["sku"]: p for p in httpx.get(f"{INV_URL}/api/products", timeout=5.0).json()["products"]}
    bev_before = before["BEV-001"]["stock"]
    snk_before = before["SNK-001"]["stock"]

    sale_resp = httpx.post(
        f"{POS_URL}/api/sales",
        json={
            "cashier_name": "Ana",
            "payment_method": "Cash",
            "discount": 4.0,
            "amount_tendered": 150.0,
            "items": [
                {"sku": "BEV-001", "quantity": 2},
                {"sku": "SNK-001", "quantity": 1},
            ],
        },
        timeout=15.0,
    )
    assert sale_resp.status_code == 201
    sale = sale_resp.json()["sale"]
    assert sale["subtotal"] == 72.0
    assert sale["total"] == 68.0
    assert sale["change_due"] == 82.0
    assert sale["receipt_no"].startswith("POS-")

    after = {p["sku"]: p for p in httpx.get(f"{INV_URL}/api/products", timeout=5.0).json()["products"]}
    assert after["BEV-001"]["stock"] == bev_before - 2
    assert after["SNK-001"]["stock"] == snk_before - 1

    movements = httpx.get(f"{INV_URL}/api/movements", timeout=5.0).json()["movements"]
    assert any(m["reference_id"] == sale["receipt_no"] and m["movement_type"] == "SALE" for m in movements)

    # Void test transaction to keep real store stock balanced
    void_resp = httpx.post(f"{POS_URL}/api/sales/{sale['id']}/void", timeout=5.0)
    assert void_resp.status_code == 200


def test_low_stock_alert_returned_on_checkout(live_services):
    resp = httpx.post(
        f"{POS_URL}/api/sales",
        json={
            "payment_method": "GCash",
            "amount_tendered": 38.0,
            "items": [{"sku": "BEV-003", "quantity": 1}],
        },
        timeout=15.0,
    )
    assert resp.status_code == 201
    data = resp.json()
    alerts = data["low_stock_alerts"]
    assert any(a["sku"] == "BEV-003" for a in alerts)

    # Void to restore stock
    httpx.post(f"{POS_URL}/api/sales/{data['sale']['id']}/void", timeout=5.0)


def test_insufficient_stock_rolls_back_atomically(live_services):
    before = {p["sku"]: p for p in httpx.get(f"{INV_URL}/api/products", timeout=5.0).json()["products"]}
    bev_before = before["BEV-001"]["stock"]
    sales_before = len(httpx.get(f"{POS_URL}/api/sales", timeout=5.0).json()["sales"])

    resp = httpx.post(
        f"{POS_URL}/api/sales",
        json={
            "payment_method": "Cash",
            "amount_tendered": 50000.0,
            "items": [
                {"sku": "BEV-001", "quantity": 2},
                {"sku": "SNK-003", "quantity": 999},
            ],
        },
        timeout=15.0,
    )
    assert resp.status_code == 409
    assert "Insufficient stock" in resp.json()["detail"]

    after = {p["sku"]: p for p in httpx.get(f"{INV_URL}/api/products", timeout=5.0).json()["products"]}
    assert after["BEV-001"]["stock"] == bev_before
    assert len(httpx.get(f"{POS_URL}/api/sales", timeout=5.0).json()["sales"]) == sales_before


def test_void_sale_restores_inventory_stock(live_services):
    before = {p["sku"]: p for p in httpx.get(f"{INV_URL}/api/products", timeout=5.0).json()["products"]}
    bev2_before = before["BEV-002"]["stock"]

    sale_resp = httpx.post(
        f"{POS_URL}/api/sales",
        json={
            "payment_method": "Card",
            "amount_tendered": 135.0,
            "items": [{"sku": "BEV-002", "quantity": 3}],
        },
        timeout=15.0,
    )
    assert sale_resp.status_code == 201
    sale_id = sale_resp.json()["sale"]["id"]

    mid = {p["sku"]: p for p in httpx.get(f"{INV_URL}/api/products", timeout=5.0).json()["products"]}
    assert mid["BEV-002"]["stock"] == bev2_before - 3

    void_resp = httpx.post(f"{POS_URL}/api/sales/{sale_id}/void", timeout=5.0)
    assert void_resp.status_code == 200
    assert void_resp.json()["status"] == "voided"

    after = {p["sku"]: p for p in httpx.get(f"{INV_URL}/api/products", timeout=5.0).json()["products"]}
    assert after["BEV-002"]["stock"] == bev2_before


def test_restock_reflects_in_pos_catalog(live_services):
    products = {p["sku"]: p for p in httpx.get(f"{INV_URL}/api/products", timeout=5.0).json()["products"]}
    snk3 = products["SNK-003"]
    orig_stock = snk3["stock"]

    r = httpx.post(
        f"{INV_URL}/api/products/{snk3['id']}/restock",
        json={"quantity": 5, "note": "Live integration check"},
        timeout=15.0,
    )
    assert r.status_code == 200

    pos_products = {p["sku"]: p for p in httpx.get(f"{POS_URL}/api/catalog", timeout=5.0).json()["products"]}
    assert pos_products["SNK-003"]["stock"] == orig_stock + 5

    # Restore original stock count
    httpx.post(
        f"{INV_URL}/api/products/{snk3['id']}/adjust",
        json={"new_stock": orig_stock, "note": "Restore baseline after test"},
        timeout=15.0,
    )


def test_inventory_offline_returns_503(live_services):
    # Stop real Inventory process to simulate real service outage
    inv_proc = live_services["inv_proc"]
    inv_proc.terminate()
    inv_proc.wait(timeout=5)

    try:
        cat_resp = httpx.get(f"{POS_URL}/api/catalog", timeout=5.0)
        assert cat_resp.status_code == 503

        sale_resp = httpx.post(
            f"{POS_URL}/api/sales",
            json={"payment_method": "Cash", "amount_tendered": 50.0, "items": [{"sku": "BEV-001", "quantity": 1}]},
            timeout=15.0,
        )
        assert sale_resp.status_code == 503
    finally:
        # Bring real Inventory Service back online
        live_services["inv_proc"] = start_service("inventory_service.app:app", 8001)
