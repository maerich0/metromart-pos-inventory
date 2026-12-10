"""Inventory Management Service (System A) for INTE 301 Integration Project.

Manages the master product catalog, stock quantities, low-stock alerts,
and atomic stock movements in its own SQLite database (inventory.db).
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DB_PATH = Path(os.getenv("INVENTORY_DB_PATH", str(BASE_DIR / "inventory.db")))
API_KEY = os.getenv("INVENTORY_API_KEY", "inte301-pos-secret-key")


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
    """Create database tables and seed initial products if empty."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.execute("BEGIN;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sku TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'General',
                unit_price REAL NOT NULL CHECK (unit_price >= 0),
                stock INTEGER NOT NULL CHECK (stock >= 0),
                reorder_level INTEGER NOT NULL DEFAULT 10 CHECK (reorder_level >= 0),
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS stock_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                sku TEXT NOT NULL,
                product_name TEXT NOT NULL,
                change_qty INTEGER NOT NULL,
                previous_stock INTEGER NOT NULL,
                new_stock INTEGER NOT NULL,
                movement_type TEXT NOT NULL,
                reference_id TEXT,
                note TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
            );
            """
        )
        existing_skus = {
            r[0].upper() for r in conn.execute("SELECT sku FROM products;").fetchall()
        }
        now = utc_now_iso()
        seed_products = [
            # Beverages
            ("BEV-001", "Bottled Mineral Water 500ml", "Beverages", 20.00, 48, 12),
            ("BEV-002", "Iced Coffee Can 240ml", "Beverages", 45.00, 24, 8),
            ("BEV-003", "Green Tea Bottle 350ml", "Beverages", 38.00, 7, 10),
            ("BEV-004", "Cola Soda 330ml Can", "Beverages", 35.00, 36, 10),
            ("BEV-005", "Lemon-Lime Soda 330ml Can", "Beverages", 35.00, 30, 10),
            ("BEV-006", "Sports Drink Blue 500ml", "Beverages", 48.00, 20, 8),
            ("BEV-007", "Mango Juice Tetra 250ml", "Beverages", 28.00, 32, 10),
            ("BEV-008", "Energy Drink 250ml", "Beverages", 55.00, 18, 6),
            ("BEV-009", "Chocolate Milk Drink 200ml", "Beverages", 26.00, 28, 10),
            ("BEV-010", "Calamansi Juice Bottle 350ml", "Beverages", 32.00, 22, 8),
            # Snacks & Biscuits
            ("SNK-001", "Classic Potato Chips 60g", "Snacks & Biscuits", 32.00, 30, 10),
            ("SNK-002", "Chocolate Wafer Bar", "Snacks & Biscuits", 18.00, 40, 12),
            ("SNK-003", "Roasted Peanuts Pack", "Snacks & Biscuits", 25.00, 5, 8),
            ("SNK-004", "Cheese Corn Puffs 55g", "Snacks & Biscuits", 24.00, 26, 8),
            ("SNK-005", "Butter Crackers (10s Pack)", "Snacks & Biscuits", 58.00, 16, 6),
            ("SNK-006", "Chocolate Chip Cookies 85g", "Snacks & Biscuits", 42.00, 20, 6),
            ("SNK-007", "Salted Sunflower Seeds 40g", "Snacks & Biscuits", 22.00, 24, 8),
            ("SNK-008", "Menthol Candy Roll", "Snacks & Biscuits", 15.00, 45, 12),
            ("SNK-009", "Spicy Corn Chips 65g", "Snacks & Biscuits", 30.00, 19, 8),
            # Instant & Pantry
            ("PNT-001", "Instant Cup Noodles Beef", "Instant & Pantry", 35.00, 28, 10),
            ("PNT-002", "3-in-1 Coffee Sachet (10s)", "Instant & Pantry", 75.00, 18, 6),
            ("PNT-003", "Instant Pancit Canton Original", "Instant & Pantry", 18.00, 50, 15),
            ("PNT-004", "Canned Corned Beef 150g", "Instant & Pantry", 52.00, 20, 6),
            ("PNT-005", "Canned Tuna Flakes in Oil 155g", "Instant & Pantry", 44.00, 24, 8),
            ("PNT-006", "Canned Sardines Tomato Sauce", "Instant & Pantry", 26.00, 30, 10),
            ("PNT-007", "Loaf Bread (Sliced)", "Instant & Pantry", 68.00, 10, 4),
            ("PNT-008", "Peanut Butter Jar 170g", "Instant & Pantry", 65.00, 12, 4),
            # Dairy & Chilled
            ("DRY-001", "Fresh Milk Carton 250ml", "Dairy & Chilled", 42.00, 18, 6),
            ("DRY-002", "Strawberry Yogurt Drink 180ml", "Dairy & Chilled", 36.00, 16, 6),
            ("DRY-003", "Sliced Cheddar Cheese 100g", "Dairy & Chilled", 62.00, 14, 5),
            ("DRY-004", "Vanilla Ice Cream Cup 100ml", "Dairy & Chilled", 30.00, 22, 8),
            # Personal Care
            ("PRC-001", "Mint Toothpaste 50ml", "Personal Care", 48.00, 16, 5),
            ("PRC-002", "Soft Bristle Toothbrush", "Personal Care", 35.00, 20, 6),
            ("PRC-003", "Antibacterial Bar Soap 90g", "Personal Care", 38.00, 25, 8),
            ("PRC-004", "Pocket Facial Tissue Pack", "Personal Care", 18.00, 36, 10),
            ("PRC-005", "Hand Sanitizer Gel 60ml", "Personal Care", 45.00, 15, 5),
            ("PRC-006", "Shampoo Sachet (6s Strip)", "Personal Care", 48.00, 22, 6),
            # Household & Essentials
            ("HSE-001", "AA Alkaline Batteries (2-Pack)", "Household", 65.00, 14, 5),
            ("HSE-002", "Dishwashing Liquid Pouch 200ml", "Household", 39.00, 18, 6),
            ("HSE-003", "Detergent Powder Sachet 70g", "Household", 14.00, 40, 12),
            ("HSE-004", "Disposable Lighter", "Household", 20.00, 25, 8),
            # School & Office
            ("SUP-001", "Ballpoint Pen (Black)", "School & Office", 15.00, 60, 15),
            ("SUP-002", "Spiral Notebook 80 Leaves", "School & Office", 48.00, 22, 8),
            ("SUP-003", "Correction Tape 5mm", "School & Office", 32.00, 16, 5),
        ]
        for sku, name, category, price, stock, reorder in seed_products:
            if sku.upper() in existing_skus:
                continue
            cur = conn.execute(
                """
                INSERT INTO products (sku, name, category, unit_price, stock, reorder_level, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?);
                """,
                (sku, name, category, price, stock, reorder, now, now),
            )
            conn.execute(
                """
                INSERT INTO stock_movements (product_id, sku, product_name, change_qty, previous_stock, new_stock, movement_type, reference_id, note, created_at)
                VALUES (?, ?, ?, ?, 0, ?, 'INITIAL', 'SEED', 'Initial catalog stock', ?);
                """,
                (cur.lastrowid, sku, name, stock, stock, now),
            )
        conn.execute("COMMIT;")


def verify_api_key(x_api_key: Optional[str] = Header(default=None)) -> str:
    """Validate the X-API-Key header for service-to-service endpoints."""
    if not x_api_key or x_api_key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header.",
        )
    return x_api_key


def row_to_product(row: sqlite3.Row) -> dict:
    """Convert a SQLite product row into a JSON-serializable dictionary."""
    stock = row["stock"]
    reorder_level = row["reorder_level"]
    return {
        "id": row["id"],
        "sku": row["sku"],
        "name": row["name"],
        "category": row["category"],
        "unit_price": round(float(row["unit_price"]), 2),
        "stock": stock,
        "reorder_level": reorder_level,
        "is_low_stock": stock <= reorder_level,
        "is_out_of_stock": stock == 0,
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# --- Pydantic Schemas ---


class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=120)
    category: str = Field(default="General", min_length=1, max_length=60)
    unit_price: float = Field(..., ge=0)
    stock: int = Field(..., ge=0)
    reorder_level: int = Field(default=10, ge=0)


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    category: Optional[str] = Field(default=None, min_length=1, max_length=60)
    unit_price: Optional[float] = Field(default=None, ge=0)
    reorder_level: Optional[int] = Field(default=None, ge=0)
    is_active: Optional[bool] = None


class RestockRequest(BaseModel):
    quantity: int = Field(..., gt=0)
    note: str = Field(default="Manual restock", max_length=200)


class AdjustStockRequest(BaseModel):
    new_stock: int = Field(..., ge=0)
    note: str = Field(default="Stock count adjustment", max_length=200)


class StockLineItem(BaseModel):
    sku: str = Field(..., min_length=1)
    quantity: int = Field(..., gt=0)


class StockBatchRequest(BaseModel):
    reference_id: str = Field(..., min_length=1, max_length=80)
    items: List[StockLineItem] = Field(..., min_length=1)
    note: Optional[str] = Field(default=None, max_length=200)


# --- FastAPI Application ---

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Inventory Management Service (System A)",
    version="1.0.0",
    description="Master product catalog, stock control, and audit log service.",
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
def health_check() -> dict:
    with get_db() as conn:
        product_count = conn.execute("SELECT COUNT(*) FROM products;").fetchone()[0]
    return {
        "status": "ok",
        "service": "inventory_service",
        "database": str(DB_PATH.name),
        "product_count": product_count,
        "timestamp": utc_now_iso(),
    }


@app.get("/api/summary")
def get_summary() -> dict:
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_skus,
                COALESCE(SUM(stock), 0) AS total_units,
                COALESCE(SUM(stock * unit_price), 0) AS total_value,
                COALESCE(SUM(CASE WHEN stock <= reorder_level AND stock > 0 THEN 1 ELSE 0 END), 0) AS low_stock_count,
                COALESCE(SUM(CASE WHEN stock = 0 THEN 1 ELSE 0 END), 0) AS out_of_stock_count
            FROM products
            WHERE is_active = 1;
            """
        ).fetchone()
    return {
        "total_skus": row["total_skus"],
        "total_units": row["total_units"],
        "total_value": round(float(row["total_value"]), 2),
        "low_stock_count": row["low_stock_count"],
        "out_of_stock_count": row["out_of_stock_count"],
    }


@app.get("/api/products")
def list_products(
    search: str = Query(default=""),
    category: str = Query(default=""),
    low_stock_only: bool = Query(default=False),
    active_only: bool = Query(default=False),
) -> dict:
    clauses = ["1=1"]
    params: list = []

    if search.strip():
        clauses.append("(LOWER(sku) LIKE ? OR LOWER(name) LIKE ?)")
        term = f"%{search.strip().lower()}%"
        params.extend([term, term])

    if category.strip() and category.strip().lower() != "all":
        clauses.append("LOWER(category) = ?")
        params.append(category.strip().lower())

    if low_stock_only:
        clauses.append("stock <= reorder_level")

    if active_only:
        clauses.append("is_active = 1")

    query = f"SELECT * FROM products WHERE {' AND '.join(clauses)} ORDER BY category ASC, name ASC;"
    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()
        categories = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT category FROM products ORDER BY category ASC;"
            ).fetchall()
        ]
    return {
        "products": [row_to_product(r) for r in rows],
        "categories": categories,
    }


@app.post("/api/products", status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate) -> dict:
    sku_clean = payload.sku.strip().upper()
    now = utc_now_iso()
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM products WHERE UPPER(sku) = ?;", (sku_clean,)
        ).fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"SKU '{sku_clean}' already exists.",
            )
        conn.execute("BEGIN;")
        cur = conn.execute(
            """
            INSERT INTO products (sku, name, category, unit_price, stock, reorder_level, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?);
            """,
            (
                sku_clean,
                payload.name.strip(),
                payload.category.strip(),
                round(payload.unit_price, 2),
                payload.stock,
                payload.reorder_level,
                now,
                now,
            ),
        )
        product_id = cur.lastrowid
        if payload.stock > 0:
            conn.execute(
                """
                INSERT INTO stock_movements (product_id, sku, product_name, change_qty, previous_stock, new_stock, movement_type, reference_id, note, created_at)
                VALUES (?, ?, ?, ?, 0, ?, 'INITIAL', 'NEW-ITEM', 'Initial stock on creation', ?);
                """,
                (product_id, sku_clean, payload.name.strip(), payload.stock, payload.stock, now),
            )
        conn.execute("COMMIT;")
        row = conn.execute("SELECT * FROM products WHERE id = ?;", (product_id,)).fetchone()
    return {"product": row_to_product(row)}


@app.put("/api/products/{product_id}")
def update_product(product_id: int, payload: ProductUpdate) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?;", (product_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Product not found.")

        name = payload.name.strip() if payload.name is not None else row["name"]
        category = payload.category.strip() if payload.category is not None else row["category"]
        unit_price = round(payload.unit_price, 2) if payload.unit_price is not None else row["unit_price"]
        reorder_level = payload.reorder_level if payload.reorder_level is not None else row["reorder_level"]
        is_active = int(payload.is_active) if payload.is_active is not None else row["is_active"]

        conn.execute(
            """
            UPDATE products
            SET name = ?, category = ?, unit_price = ?, reorder_level = ?, is_active = ?, updated_at = ?
            WHERE id = ?;
            """,
            (name, category, unit_price, reorder_level, is_active, utc_now_iso(), product_id),
        )
        updated = conn.execute("SELECT * FROM products WHERE id = ?;", (product_id,)).fetchone()
    return {"product": row_to_product(updated)}


@app.post("/api/products/{product_id}/restock")
def restock_product(product_id: int, payload: RestockRequest) -> dict:
    now = utc_now_iso()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        row = conn.execute("SELECT * FROM products WHERE id = ?;", (product_id,)).fetchone()
        if not row:
            conn.execute("ROLLBACK;")
            raise HTTPException(status_code=404, detail="Product not found.")

        prev_stock = row["stock"]
        new_stock = prev_stock + payload.quantity
        conn.execute(
            "UPDATE products SET stock = ?, updated_at = ? WHERE id = ?;",
            (new_stock, now, product_id),
        )
        conn.execute(
            """
            INSERT INTO stock_movements (product_id, sku, product_name, change_qty, previous_stock, new_stock, movement_type, reference_id, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'RESTOCK', 'ADMIN', ?, ?);
            """,
            (product_id, row["sku"], row["name"], payload.quantity, prev_stock, new_stock, payload.note.strip(), now),
        )
        conn.execute("COMMIT;")
        updated = conn.execute("SELECT * FROM products WHERE id = ?;", (product_id,)).fetchone()
    return {"product": row_to_product(updated)}


@app.post("/api/products/{product_id}/adjust")
def adjust_product_stock(product_id: int, payload: AdjustStockRequest) -> dict:
    now = utc_now_iso()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        row = conn.execute("SELECT * FROM products WHERE id = ?;", (product_id,)).fetchone()
        if not row:
            conn.execute("ROLLBACK;")
            raise HTTPException(status_code=404, detail="Product not found.")

        prev_stock = row["stock"]
        diff = payload.new_stock - prev_stock
        conn.execute(
            "UPDATE products SET stock = ?, updated_at = ? WHERE id = ?;",
            (payload.new_stock, now, product_id),
        )
        conn.execute(
            """
            INSERT INTO stock_movements (product_id, sku, product_name, change_qty, previous_stock, new_stock, movement_type, reference_id, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'ADJUSTMENT', 'ADMIN', ?, ?);
            """,
            (product_id, row["sku"], row["name"], diff, prev_stock, payload.new_stock, payload.note.strip(), now),
        )
        conn.execute("COMMIT;")
        updated = conn.execute("SELECT * FROM products WHERE id = ?;", (product_id,)).fetchone()
    return {"product": row_to_product(updated)}


@app.post("/api/stock/deduct", dependencies=[Depends(verify_api_key)])
def deduct_stock(payload: StockBatchRequest) -> dict:
    """Atomically validate and deduct stock for a POS sale."""
    now = utc_now_iso()
    # Aggregate duplicate SKUs in case a request repeats the same SKU
    aggregated: dict[str, int] = {}
    for item in payload.items:
        sku = item.sku.strip().upper()
        aggregated[sku] = aggregated.get(sku, 0) + item.quantity

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            product_rows: dict[str, sqlite3.Row] = {}
            for sku, qty in aggregated.items():
                row = conn.execute(
                    "SELECT * FROM products WHERE UPPER(sku) = ?;", (sku,)
                ).fetchone()
                if not row or not row["is_active"]:
                    conn.execute("ROLLBACK;")
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Product SKU '{sku}' not found or inactive.",
                    )
                if row["stock"] < qty:
                    conn.execute("ROLLBACK;")
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            f"Insufficient stock for {row['name']} ({sku}): "
                            f"requested {qty}, available {row['stock']}."
                        ),
                    )
                product_rows[sku] = row

            updated_products = []
            low_stock_alerts = []
            for sku, qty in aggregated.items():
                row = product_rows[sku]
                prev_stock = row["stock"]
                new_stock = prev_stock - qty
                conn.execute(
                    "UPDATE products SET stock = ?, updated_at = ? WHERE id = ?;",
                    (new_stock, now, row["id"]),
                )
                conn.execute(
                    """
                    INSERT INTO stock_movements (product_id, sku, product_name, change_qty, previous_stock, new_stock, movement_type, reference_id, note, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'SALE', ?, ?, ?);
                    """,
                    (
                        row["id"],
                        row["sku"],
                        row["name"],
                        -qty,
                        prev_stock,
                        new_stock,
                        payload.reference_id,
                        payload.note or f"POS checkout {payload.reference_id}",
                        now,
                    ),
                )
                updated_row = conn.execute(
                    "SELECT * FROM products WHERE id = ?;", (row["id"],)
                ).fetchone()
                product_dict = row_to_product(updated_row)
                updated_products.append(product_dict)
                if product_dict["is_low_stock"]:
                    low_stock_alerts.append(
                        {
                            "sku": product_dict["sku"],
                            "name": product_dict["name"],
                            "stock": product_dict["stock"],
                            "reorder_level": product_dict["reorder_level"],
                        }
                    )

            conn.execute("COMMIT;")
        except HTTPException:
            raise
        except Exception as exc:
            conn.execute("ROLLBACK;")
            raise HTTPException(status_code=500, detail=f"Stock deduction failed: {exc}")

    return {
        "status": "deducted",
        "reference_id": payload.reference_id,
        "updated_products": updated_products,
        "low_stock_alerts": low_stock_alerts,
    }


@app.post("/api/stock/restore", dependencies=[Depends(verify_api_key)])
def restore_stock(payload: StockBatchRequest) -> dict:
    """Restore stock quantities (e.g., on voided sale or compensation rollback)."""
    now = utc_now_iso()
    aggregated: dict[str, int] = {}
    for item in payload.items:
        sku = item.sku.strip().upper()
        aggregated[sku] = aggregated.get(sku, 0) + item.quantity

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        for sku, qty in aggregated.items():
            row = conn.execute(
                "SELECT * FROM products WHERE UPPER(sku) = ?;", (sku,)
            ).fetchone()
            if not row:
                conn.execute("ROLLBACK;")
                raise HTTPException(status_code=404, detail=f"SKU '{sku}' not found.")
            prev_stock = row["stock"]
            new_stock = prev_stock + qty
            conn.execute(
                "UPDATE products SET stock = ?, updated_at = ? WHERE id = ?;",
                (new_stock, now, row["id"]),
            )
            conn.execute(
                """
                INSERT INTO stock_movements (product_id, sku, product_name, change_qty, previous_stock, new_stock, movement_type, reference_id, note, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'VOID_RESTORE', ?, ?, ?);
                """,
                (
                    row["id"],
                    row["sku"],
                    row["name"],
                    qty,
                    prev_stock,
                    new_stock,
                    payload.reference_id,
                    payload.note or f"Stock restored for {payload.reference_id}",
                    now,
                ),
            )
        conn.execute("COMMIT;")

    return {"status": "restored", "reference_id": payload.reference_id}


@app.get("/api/movements")
def list_movements(limit: int = Query(default=50, ge=1, le=200)) -> dict:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM stock_movements ORDER BY id DESC LIMIT ?;", (limit,)
        ).fetchall()
    return {
        "movements": [dict(r) for r in rows],
    }


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8001, reload=False)
