"""Point of Sale (POS) Service (System B) for INTE 301 Integration Project.

Provides cashier checkout, receipt generation, and sales history in its own
SQLite database (pos.db), integrating with System A (Inventory Service) via REST API.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Generator, List, Optional

import httpx
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DB_PATH = Path(os.getenv("POS_DB_PATH", str(BASE_DIR / "pos.db")))
INVENTORY_BASE_URL = os.getenv("INVENTORY_BASE_URL", "http://127.0.0.1:8001")
INVENTORY_API_KEY = os.getenv("INVENTORY_API_KEY", "inte301-pos-secret-key")


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Yield a SQLite connection configured with row factory and foreign keys."""
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Create POS database tables if they do not exist."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.execute("BEGIN;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt_no TEXT UNIQUE NOT NULL,
                cashier_name TEXT NOT NULL DEFAULT 'Cashier 1',
                payment_method TEXT NOT NULL DEFAULT 'Cash',
                subtotal REAL NOT NULL,
                discount REAL NOT NULL DEFAULT 0,
                total REAL NOT NULL,
                amount_tendered REAL NOT NULL,
                change_due REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'COMPLETED',
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sale_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_id INTEGER NOT NULL,
                sku TEXT NOT NULL,
                product_name TEXT NOT NULL,
                unit_price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                line_total REAL NOT NULL,
                FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE
            );
            """
        )
        conn.execute("COMMIT;")


def generate_receipt_no(conn: sqlite3.Connection) -> str:
    """Generate a sequential receipt number such as POS-20261210-0001."""
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    prefix = f"POS-{date_part}-"
    row = conn.execute(
        "SELECT COUNT(*) FROM sales WHERE receipt_no LIKE ?;", (f"{prefix}%",)
    ).fetchone()
    seq = (row[0] or 0) + 1
    return f"{prefix}{seq:04d}"


# --- Pydantic Schemas ---


class CartItem(BaseModel):
    sku: str = Field(..., min_length=1)
    quantity: int = Field(..., gt=0)


class CheckoutRequest(BaseModel):
    cashier_name: str = Field(default="Cashier 1", min_length=1, max_length=60)
    payment_method: str = Field(default="Cash", pattern="^(Cash|GCash|Card)$")
    discount: float = Field(default=0.0, ge=0.0)
    amount_tendered: float = Field(..., ge=0.0)
    items: List[CartItem] = Field(..., min_length=1)


# --- FastAPI Application ---

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    app.state.http_client = httpx.AsyncClient(base_url=INVENTORY_BASE_URL, timeout=10.0)
    try:
        yield
    finally:
        await app.state.http_client.aclose()


app = FastAPI(
    title="Point of Sale (POS) Service (System B)",
    version="1.0.0",
    description="Cashier checkout, receipting, and sales ledger integrated with Inventory.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", include_in_schema=False)
def serve_ui() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health_check() -> dict:
    inventory_status = "offline"
    try:
        resp = await app.state.http_client.get("/api/health")
        if resp.status_code == 200:
            inventory_status = "connected"
    except httpx.HTTPError:
        inventory_status = "offline"

    with get_db() as conn:
        sales_count = conn.execute("SELECT COUNT(*) FROM sales;").fetchone()[0]

    return {
        "status": "ok",
        "service": "pos_service",
        "database": str(DB_PATH.name),
        "inventory_connection": inventory_status,
        "inventory_url": INVENTORY_BASE_URL,
        "sales_count": sales_count,
        "timestamp": utc_now_iso(),
    }


@app.get("/api/catalog")
async def get_catalog(search: str = Query(default=""), category: str = Query(default="")) -> dict:
    """Fetch live active product catalog and stock levels from Inventory Service."""
    try:
        resp = await app.state.http_client.get(
            "/api/products",
            params={"search": search, "category": category, "active_only": "true"},
        )
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail="Inventory Service returned an error while fetching catalog.",
        )
    except httpx.HTTPError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Inventory Service is unreachable. Please ensure System A is running.",
        )


@app.get("/api/sales/summary")
def get_sales_summary() -> dict:
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS completed_orders,
                COALESCE(SUM(total), 0) AS total_revenue,
                COALESCE(SUM(discount), 0) AS total_discounts
            FROM sales
            WHERE status = 'COMPLETED';
            """
        ).fetchone()
        items_row = conn.execute(
            """
            SELECT COALESCE(SUM(si.quantity), 0) AS items_sold
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            WHERE s.status = 'COMPLETED';
            """
        ).fetchone()
    return {
        "completed_orders": row["completed_orders"],
        "total_revenue": round(float(row["total_revenue"]), 2),
        "total_discounts": round(float(row["total_discounts"]), 2),
        "items_sold": items_row["items_sold"],
    }


@app.get("/api/sales")
def list_sales(limit: int = Query(default=50, ge=1, le=200)) -> dict:
    with get_db() as conn:
        sales_rows = conn.execute(
            "SELECT * FROM sales ORDER BY id DESC LIMIT ?;", (limit,)
        ).fetchall()
        sales_list = []
        for s in sales_rows:
            items = conn.execute(
                "SELECT sku, product_name, unit_price, quantity, line_total FROM sale_items WHERE sale_id = ?;",
                (s["id"],),
            ).fetchall()
            sale_dict = dict(s)
            sale_dict["items"] = [dict(i) for i in items]
            sales_list.append(sale_dict)
    return {"sales": sales_list}


@app.post("/api/sales", status_code=status.HTTP_201_CREATED)
async def create_sale(payload: CheckoutRequest) -> dict:
    """Process a checkout: verify prices with Inventory, deduct stock, and record receipt."""
    # Merge duplicate SKUs in cart
    merged_cart: dict[str, int] = {}
    for item in payload.items:
        sku = item.sku.strip().upper()
        merged_cart[sku] = merged_cart.get(sku, 0) + item.quantity

    # 1. Fetch authoritative prices & product names from Inventory Service
    try:
        cat_resp = await app.state.http_client.get("/api/products", params={"active_only": "true"})
        cat_resp.raise_for_status()
        catalog = {p["sku"].upper(): p for p in cat_resp.json().get("products", [])}
    except httpx.HTTPError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Inventory Service is unreachable. Checkout aborted to prevent overselling.",
        )

    line_items = []
    subtotal = 0.0
    for sku, qty in merged_cart.items():
        product = catalog.get(sku)
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product '{sku}' is unavailable or inactive in Inventory.",
            )
        unit_price = round(float(product["unit_price"]), 2)
        line_total = round(unit_price * qty, 2)
        subtotal += line_total
        line_items.append(
            {
                "sku": product["sku"],
                "product_name": product["name"],
                "unit_price": unit_price,
                "quantity": qty,
                "line_total": line_total,
            }
        )

    subtotal = round(subtotal, 2)
    discount = round(min(payload.discount, subtotal), 2)
    total = round(subtotal - discount, 2)

    amount_tendered = round(payload.amount_tendered, 2)
    if payload.payment_method != "Cash" and amount_tendered < total:
        amount_tendered = total

    if amount_tendered < total:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient payment: total is ₱{total:.2f}, tendered ₱{amount_tendered:.2f}.",
        )

    change_due = round(amount_tendered - total, 2)

    with get_db() as conn:
        receipt_no = generate_receipt_no(conn)

    # 2. Atomically deduct stock in Inventory Service
    deduct_payload = {
        "reference_id": receipt_no,
        "items": [{"sku": i["sku"], "quantity": i["quantity"]} for i in line_items],
        "note": f"POS sale by {payload.cashier_name.strip()} ({payload.payment_method})",
    }
    try:
        deduct_resp = await app.state.http_client.post(
            "/api/stock/deduct",
            json=deduct_payload,
            headers={"X-API-Key": INVENTORY_API_KEY},
        )
    except httpx.HTTPError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to reach Inventory Service during stock deduction.",
        )

    if deduct_resp.status_code != 200:
        err_detail = deduct_resp.json().get("detail", "Stock deduction rejected by Inventory.")
        raise HTTPException(status_code=deduct_resp.status_code, detail=err_detail)

    deduct_data = deduct_resp.json()
    now = utc_now_iso()

    # 3. Persist sale & line items in pos.db (with compensating restore if DB write fails)
    try:
        with get_db() as conn:
            conn.execute("BEGIN;")
            cur = conn.execute(
                """
                INSERT INTO sales (receipt_no, cashier_name, payment_method, subtotal, discount, total, amount_tendered, change_due, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'COMPLETED', ?);
                """,
                (
                    receipt_no,
                    payload.cashier_name.strip(),
                    payload.payment_method,
                    subtotal,
                    discount,
                    total,
                    amount_tendered,
                    change_due,
                    now,
                ),
            )
            sale_id = cur.lastrowid
            for li in line_items:
                conn.execute(
                    """
                    INSERT INTO sale_items (sale_id, sku, product_name, unit_price, quantity, line_total)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        sale_id,
                        li["sku"],
                        li["product_name"],
                        li["unit_price"],
                        li["quantity"],
                        li["line_total"],
                    ),
                )
            conn.execute("COMMIT;")
    except Exception as exc:
        # Compensating transaction: restore stock in Inventory if POS DB write failed
        try:
            await app.state.http_client.post(
                "/api/stock/restore",
                json=deduct_payload,
                headers={"X-API-Key": INVENTORY_API_KEY},
            )
        except httpx.HTTPError:
            pass
        raise HTTPException(status_code=500, detail=f"Failed to record POS sale: {exc}")

    return {
        "sale": {
            "id": sale_id,
            "receipt_no": receipt_no,
            "cashier_name": payload.cashier_name.strip(),
            "payment_method": payload.payment_method,
            "subtotal": subtotal,
            "discount": discount,
            "total": total,
            "amount_tendered": amount_tendered,
            "change_due": change_due,
            "status": "COMPLETED",
            "created_at": now,
            "items": line_items,
        },
        "low_stock_alerts": deduct_data.get("low_stock_alerts", []),
    }


@app.post("/api/sales/{sale_id}/void")
async def void_sale(sale_id: int) -> dict:
    """Void a completed sale and restore deducted stock back to Inventory Service."""
    with get_db() as conn:
        sale = conn.execute("SELECT * FROM sales WHERE id = ?;", (sale_id,)).fetchone()
        if not sale:
            raise HTTPException(status_code=404, detail="Sale not found.")
        if sale["status"] == "VOIDED":
            raise HTTPException(status_code=409, detail="Sale is already voided.")
        items = conn.execute(
            "SELECT sku, quantity FROM sale_items WHERE sale_id = ?;", (sale_id,)
        ).fetchall()

    restore_payload = {
        "reference_id": sale["receipt_no"],
        "items": [{"sku": i["sku"], "quantity": i["quantity"]} for i in items],
        "note": f"Voided receipt {sale['receipt_no']}",
    }
    try:
        resp = await app.state.http_client.post(
            "/api/stock/restore",
            json=restore_payload,
            headers={"X-API-Key": INVENTORY_API_KEY},
        )
        if resp.status_code != 200:
            raise HTTPException(
                status_code=resp.status_code,
                detail=resp.json().get("detail", "Inventory failed to restore stock."),
            )
    except httpx.HTTPError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Inventory Service unreachable; cannot void sale right now.",
        )

    with get_db() as conn:
        conn.execute("UPDATE sales SET status = 'VOIDED' WHERE id = ?;", (sale_id,))

    return {"status": "voided", "receipt_no": sale["receipt_no"]}


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8002, reload=False)
