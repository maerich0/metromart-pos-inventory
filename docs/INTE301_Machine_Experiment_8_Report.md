# Polytechnic University of the Philippines — STO. TOMAS Campus

| COURSE | PROFESSOR | CATEGORY | REMARKS |
| :--- | :--- | :--- | :--- |
| **INTE 301 SYSTEM INTEGRATION AND ARCHITECTURE 1** | Engr. Rionel B. Caldo | Machine Experiment No. 8 | |

**Name(s):**
- Surname1, First Name1, M.I.1
- Surname2, First Name2, M.I.2

**Year/Section:** `____________________`  
**Date:** `2026-12-10`

---

## Machine Experiment No. 8
### Integrated Point of Sale (POS) and Inventory Management System

---

### I. Problem Specification

Retail operations that maintain separate Point of Sale (POS) registers and inventory ledgers frequently suffer from overselling out-of-stock items, manual reconciliation errors, and delayed restocking alerts.

The objective of this machine experiment is to design, implement, test, and document a small integrated IT solution connecting **two independent systems with separate databases**:
1. **Inventory Management Service (System A)** — manages the master product catalog, pricing, stock levels, reorder thresholds, restocking, and a stock movement audit trail in `inventory.db`.
2. **Point of Sale Service (System B)** — manages cashier checkout, payment computation, sequential receipt generation, sales history, and transaction voiding in `pos.db`.

The two systems must communicate in real time over HTTP/REST with API key authentication (`X-API-Key`), enforce atomic stock deduction during checkout, propagate low-stock alerts, and handle failure scenarios (insufficient stock, unauthorized requests, and service downtime) without corrupting either database.

---

### II. Results and Discussion

The project was executed across the six required integration stages (**Requirements → Architecture → Prototype → Test → Document → Present**) for **MetroMart Retail**, a live two-service minimart solution.

#### Stage 1: Requirements
- **User Roles:** Inventory Admin (catalog, pricing, restocking, audit log) and Cashier (checkout, discounts, payments, receipts, voiding).
- **Core Integration Requirements:** Real-time catalog/price sync (`System A → System B`), atomic stock deduction (`System B → System A`), low-stock alert propagation (`System A → System B`), `X-API-Key` authentication, `409 Conflict` rejection on insufficient stock, `503` handling when System A is offline, and stock restoration on voided sales.
- **Detailed Artifact:** [01_requirements.md](01_requirements.md)

#### Stage 2: Architecture
System A (`inventory_service`, port `8001`, `inventory.db`) and System B (`pos_service`, port `8002`, `pos.db`) run as independent FastAPI services in SQLite `WAL` mode, connected via a persistent pooled `httpx.AsyncClient` and `X-API-Key` authentication.
- **Detailed Artifact:** [02_architecture.md](02_architecture.md)

#### System Architecture Diagrams

**1. System Context Diagram**
```mermaid
flowchart LR
    Admin([Inventory Admin]) -->|Web Browser :8001| InvUI[Inventory Admin UI]
    Cashier([Cashier]) -->|Web Browser :8002| PosUI[POS Terminal UI]

    InvUI --> InvAPI[Inventory Service - FastAPI :8001]
    PosUI --> PosAPI[POS Service - FastAPI :8002]

    InvAPI --> InvDB[(inventory.db - SQLite)]
    PosAPI --> PosDB[(pos.db - SQLite)]

    PosAPI <-->|HTTP / REST + X-API-Key| InvAPI
```

**2. Checkout Sequence Diagram**
```mermaid
sequenceDiagram
    actor Cashier
    participant POS as POS Service (:8002)
    participant POSDB as pos.db
    participant INV as Inventory Service (:8001)
    participant INVDB as inventory.db

    Cashier->>POS: POST /api/sales (cart, payment, discount)
    POS->>INV: GET /api/products?active_only=true
    INV->>INVDB: Query active products & authoritative prices
    INV-->>POS: 200 OK (catalog)

    POS->>POS: Compute subtotal, total, change & receipt_no
    POS->>INV: POST /api/stock/deduct (X-API-Key, receipt_no, items)
    INV->>INVDB: BEGIN IMMEDIATE -> Check stock -> Deduct & Log SALE

    alt Insufficient Stock
        INVDB-->>INV: Rollback
        INV-->>POS: 409 Conflict
        POS-->>Cashier: 409 Error (Sale aborted)
    else Sufficient Stock
        INVDB-->>INV: COMMIT
        INV-->>POS: 200 OK (updated_products + low_stock_alerts)
        POS->>POSDB: INSERT sales & sale_items -> COMMIT
        POS-->>Cashier: 201 Created (Receipt + Low-Stock Alerts)
    end
```

**3. Database Entity-Relationship Diagram**
```mermaid
erDiagram
    PRODUCTS {
        int id PK
        string sku UK
        string name
        string category
        float unit_price
        int stock
        int reorder_level
        int is_active
    }
    STOCK_MOVEMENTS {
        int id PK
        int product_id FK
        string sku
        int change_qty
        int previous_stock
        int new_stock
        string movement_type
        string reference_id
    }
    SALES {
        int id PK
        string receipt_no UK
        string cashier_name
        string payment_method
        float subtotal
        float discount
        float total
        string status
    }
    SALE_ITEMS {
        int id PK
        int sale_id FK
        string sku
        string product_name
        float unit_price
        int quantity
        float line_total
    }

    PRODUCTS ||--o{ STOCK_MOVEMENTS : logs
    SALES ||--o{ SALE_ITEMS : contains
```

#### Stage 3: Prototype

- **System A (MetroMart Inventory — `:8001`):** Manages 44 minimart products across 7 categories (*Beverages, Snacks & Biscuits, Instant & Pantry, Dairy & Chilled, Personal Care, Household, School & Office*), atomic `BEGIN IMMEDIATE` stock deduction, restocking, and `stock_movements` audit logging.
- **System B (MetroMart POS — `:8002`):** Provides cashier checkout with quick-cash presets (`Exact`, `₱100`, `₱500`, `₱1,000`), discounts, Cash/GCash/Card payments, thermal-style printable receipts, transaction history, and sale voiding with automatic stock restoration.

##### A) Source Code

**GitHub Repository:** https://github.com/maerich0/metromart-pos-inventory

The complete source code is organized under `metromart-pos-inventory/`:
- **System A (Inventory Service):**
  - Backend API & SQLite logic: `inventory_service/app.py`
  - Admin Web UI: `inventory_service/static/index.html`, `styles.css`, `app.js`
- **System B (POS Service):**
  - Backend API, REST Client & SQLite logic: `pos_service/app.py`
  - Cashier Web UI: `pos_service/static/index.html`, `styles.css`, `app.js`
- **Automated Integration Tests:** `tests/test_integration.py`
- **System Launcher:** `run.py` (cross-platform Python process manager)

#### Stage 4: Test

##### B) Simulation Results

Eight automated live HTTP integration tests (`pytest tests/test_integration.py -v`) were executed directly against the running Inventory (`:8001`) and POS (`:8002`) services and their project databases (`inventory.db` and `pos.db`):

| Test Case | Description | Result |
| :--- | :--- | :--- |
| `test_health_and_catalog_sync` | Verifies both live services start, connect to `inventory.db` and `pos.db`, and sync the catalog. | **PASSED** |
| `test_api_key_required_for_stock_deduction` | Verifies missing/invalid `X-API-Key` returns `401 Unauthorized`. | **PASSED** |
| `test_checkout_deducts_stock_and_records_movement` | Verifies POS checkout calculates totals/change, deducts stock in System A, and logs `SALE` movements. | **PASSED** |
| `test_low_stock_alert_returned_on_checkout` | Verifies System A returns `low_stock_alerts` when stock drops at/below reorder threshold. | **PASSED** |
| `test_insufficient_stock_rolls_back_atomically` | Verifies `409 Conflict` aborts checkout with zero partial stock deduction and zero orphan sales. | **PASSED** |
| `test_void_sale_restores_inventory_stock` | Verifies voiding a POS receipt restores exact stock quantities in System A. | **PASSED** |
| `test_restock_reflects_in_pos_catalog` | Verifies restocking in System A immediately updates System B's catalog. | **PASSED** |
| `test_inventory_offline_returns_503` | Verifies System B returns `503 Service Unavailable` cleanly when System A is offline. | **PASSED** |

**Summary:** `8 passed in 19.89s` — Full test matrix in [03_test_cases_and_results.md](03_test_cases_and_results.md).

#### Stage 5: Document
Setup instructions, environment configuration, API reference, and database schemas are documented in [04_technical_documentation.md](04_technical_documentation.md) and the repository [README.md](../README.md).

#### Stage 6: Present
Presentation slides summarizing the problem, architecture, workflow, and test results are prepared in [05_presentation_slides.md](05_presentation_slides.md).

---

### III. Conclusion

In this machine experiment, an integrated Point of Sale (POS) and Inventory Management solution was successfully developed by connecting two independent FastAPI services and two separate SQLite databases over authenticated REST APIs. Through atomic `BEGIN IMMEDIATE` database transactions, authoritative catalog synchronization, low-stock alert propagation, transaction voiding with stock restoration, and graceful `503` offline handling, the system eliminates overselling and manual reconciliation errors. All eight automated integration tests passed, confirming that both systems operate reliably together as a cohesive, production-ready retail solution.

---

**Recommended Export Filename Convention:** `INTE301_surname1_surname2_machine8.pdf`
