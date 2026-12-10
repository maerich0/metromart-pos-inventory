# 1. Requirements Specification

**Project:** Integrated Point of Sale (POS) & Inventory Management System  
**Course:** INTE 301 – System Integration and Architecture 1  

---

## 1.1 Problem Statement
Small retail stores often operate their Point of Sale (POS) register separately from their inventory spreadsheet or warehouse ledger. This leads to:
- **Overselling:** Cashiers sell items that are already out of stock.
- **Manual reconciliation errors:** End-of-day stock counts do not match recorded sales.
- **Delayed restocking:** Managers only notice depleted items after shelves are empty.

## 1.2 Objectives
1. Connect two independent systems—**Inventory Management Service (System A)** and **Point of Sale Service (System B)**—each with its own SQLite database.
2. Synchronize live product catalog, pricing, and stock availability from System A to System B.
3. Enforce atomic stock deduction during checkout and provide immediate low-stock alerts.
4. Handle integration failures gracefully (insufficient stock, unauthorized API access, or offline Inventory service).

## 1.3 User Roles
- **Inventory Admin:** Manages product catalog, unit prices, reorder thresholds, restocking, and audits stock movements.
- **Cashier:** Searches products, builds customer orders, applies discounts, processes payments (Cash, GCash, Card), prints receipts, and voids erroneous transactions.

## 1.4 Functional Requirements
| ID | Requirement | System |
| :--- | :--- | :--- |
| FR-01 | Create, edit, and search products with SKU, category, unit price, stock, and reorder threshold. | System A |
| FR-02 | Restock products and record every stock change (`INITIAL`, `SALE`, `RESTOCK`, `ADJUSTMENT`, `VOID_RESTORE`) in an audit log. | System A |
| FR-03 | Fetch live active products and current stock levels from Inventory before and during checkout. | System B |
| FR-04 | Atomically validate and deduct stock on checkout; reject entire order (`409 Conflict`) if any item has insufficient stock. | System A ↔ B |
| FR-05 | Calculate subtotal, discount, total due, and change (with quick-cash presets); generate sequential thermal-style receipts (`POS-YYYYMMDD-XXXX`). | System B |
| FR-06 | Return low-stock alerts to the POS UI when an item's post-sale stock is at or below its reorder threshold. | System A → B |
| FR-07 | Support voiding a completed sale and automatically restoring deducted stock back to Inventory. | System B → A |

## 1.5 Non-Functional Requirements
- **Atomicity & Concurrency:** SQLite `WAL` journal mode (`PRAGMA journal_mode = WAL`) and `BEGIN IMMEDIATE` transactions prevent race conditions and partial deductions.
- **Security:** Service-to-service stock mutation endpoints (`/api/stock/deduct`, `/api/stock/restore`) require a valid `X-API-Key` header.
- **Fault Tolerance:** If System A is unreachable, System B returns `503 Service Unavailable` and aborts checkout rather than creating inconsistent records.
- **Usability:** Responsive web interfaces on both ports (`:8001` and `:8002`) with live connection indicators and printable receipts.
