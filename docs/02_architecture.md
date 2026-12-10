# 2. System Architecture & Diagrams

## 2.1 System Context Diagram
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

## 2.2 Component & Integration Architecture
- **System A (`inventory_service/app.py`, port `8001`)**
  - Owns `inventory.db` (`products`, `stock_movements`) in SQLite WAL mode.
  - Idempotently seeds 44 minimart items across 7 categories (`Beverages`, `Snacks & Biscuits`, `Instant & Pantry`, `Dairy & Chilled`, `Personal Care`, `Household`, `School & Office`).
  - Exposes catalog read APIs (`GET /api/products`) and protected stock mutation APIs (`POST /api/stock/deduct`, `POST /api/stock/restore`).
- **System B (`pos_service/app.py`, port `8002`)**
  - Owns `pos.db` (`sales`, `sale_items`) in SQLite WAL mode.
  - Uses a persistent pooled `httpx.AsyncClient` (managed via FastAPI `lifespan`) to communicate with System A using `X-API-Key` authentication.
  - Implements compensating rollback (`POST /api/stock/restore`) if local POS persistence fails after stock deduction.

## 2.3 Checkout Sequence Diagram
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

## 2.4 Database Entity-Relationship Diagram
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
