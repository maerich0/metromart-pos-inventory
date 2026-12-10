# Presentation Slides — MetroMart POS & Inventory System

## Slide 1: Title
- **MetroMart: Integrated Point of Sale (POS) & Inventory Management System**
- INTE 301 – System Integration and Architecture 1 | Machine Experiment No. 8

## Slide 2: Problem Statement & Objectives
- **Problem:** Separate POS and inventory ledgers cause overselling, manual reconciliation errors, and delayed restocking.
- **Objectives:**
  - Connect two independent services with separate SQLite databases over REST.
  - Synchronize live catalog, pricing, and stock levels in real time.
  - Enforce atomic stock deduction and propagate low-stock alerts.
  - Handle insufficient stock (`409`), unauthorized requests (`401`), and service downtime (`503`) gracefully.

## Slide 3: System Architecture
- **System A — MetroMart Inventory (`:8001`, `inventory.db`):** Master catalog (44 minimart items across 7 categories), stock control, restocking, and movement audit log.
- **System B — MetroMart POS (`:8002`, `pos.db`):** Cashier register, quick-cash calculation, thermal-style receipts, sales history, and voiding.
- **Integration:** HTTP/REST over pooled `httpx.AsyncClient` secured by `X-API-Key`, with SQLite `WAL` mode and `BEGIN IMMEDIATE` transactions.

## Slide 4: Integration Workflow
- **Catalog Sync:** POS fetches active products and authoritative prices from Inventory (`GET /api/products?active_only=true`).
- **Atomic Checkout:** POS sends `POST /api/stock/deduct` with `X-API-Key` and receipt number.
  - **Success:** Inventory deducts stock, logs `SALE`, and returns `low_stock_alerts`; POS saves receipt.
  - **Insufficient Stock:** Inventory rolls back and returns `409 Conflict`; POS aborts checkout.
  - **Voiding:** POS calls `POST /api/stock/restore` to return items to stock.

## Slide 5: Verification & Results
- **8/8 Automated Live HTTP Integration Tests Passed** (`19.89s`):
  - Health & catalog sync (44 minimart items)
  - API key enforcement (`401`)
  - End-to-end checkout & stock movement logging
  - Low-stock alert propagation
  - Insufficient stock atomic rollback (`409`)
  - Void sale stock restoration
  - Restock synchronization
  - Inventory offline resilience (`503`)

## Slide 6: Conclusion
- Successfully integrated two independent services and databases into a cohesive, real-world retail solution that prevents overselling and keeps inventory and sales synchronized in real time.
