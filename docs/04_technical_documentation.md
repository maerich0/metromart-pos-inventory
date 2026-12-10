# 4. Technical Documentation

## 4.1 Prerequisites
- Python 3.10+ (tested on Python 3.12.4)
- Windows PowerShell (or any terminal)

## 4.2 Installation & Running
1. Navigate to the project folder:
   ```bash
   cd path/to/metromart-pos-inventory
   ```
2. Launch both services together using Python:
   ```bash
   python run.py
   ```
   This starts:
   - **Inventory Management Service (System A):** `http://127.0.0.1:8001`
   - **Point of Sale Terminal (System B):** `http://127.0.0.1:8002`

## 4.3 Environment Variables (Optional)
| Variable | Default | Description |
| :--- | :--- | :--- |
| `INVENTORY_API_KEY` | `metromart-pos-secret-key` | Shared secret sent in `X-API-Key` header |
| `INVENTORY_BASE_URL` | `http://127.0.0.1:8001` | Base URL used by POS Service |
| `INVENTORY_DB_PATH` | `inventory_service/inventory.db` | SQLite path for System A |
| `POS_DB_PATH` | `pos_service/pos.db` | SQLite path for System B |

## 4.4 API Reference Summary

### System A — Inventory Service (`:8001`)
- `GET /api/health` — Service health and product count
- `GET /api/summary` — KPI summary (SKUs, total units, value, low-stock count)
- `GET /api/products` — Filterable product catalog
- `POST /api/products` — Add new product
- `PUT /api/products/{id}` — Update product details
- `POST /api/products/{id}/restock` — Add stock & log `RESTOCK`
- `POST /api/products/{id}/adjust` — Adjust stock & log `ADJUSTMENT`
- `POST /api/stock/deduct` *(Protected)* — Atomic batch deduction for POS
- `POST /api/stock/restore` *(Protected)* — Atomic batch restore for void/rollback
- `GET /api/movements` — Stock movement audit trail

### System B — POS Service (`:8002`)
- `GET /api/health` — POS health and Inventory connection status
- `GET /api/catalog` — Live active catalog proxied from System A
- `GET /api/sales/summary` — Revenue, completed orders, items sold, discounts
- `GET /api/sales` — Sales ledger with line items
- `POST /api/sales` — Checkout, atomic Inventory deduction, and receipt generation
- `POST /api/sales/{id}/void` — Void sale and restore Inventory stock

## 4.5 Running Automated Tests
```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_integration.py -v
```
