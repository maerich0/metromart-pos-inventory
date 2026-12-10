# 3. Test Cases & Simulation Results

All integration tests are automated in [tests/test_integration.py](../tests/test_integration.py) using `pytest` and real HTTP requests (`httpx`) against the live Inventory (`http://127.0.0.1:8001`) and POS (`http://127.0.0.1:8002`) services backed by `inventory.db` and `pos.db`.

## 3.1 Test Matrix

| Test ID | Scenario | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| TC-01 | Service health & catalog sync | Both services report `ok`; POS sees `inventory_connection: connected` and 44 minimart products. | Matched expected (44 items) | **PASSED** |
| TC-02 | API key enforcement on stock deduction | Requests to `POST /api/stock/deduct` without or with invalid `X-API-Key` return `401 Unauthorized`. | Returned `401` | **PASSED** |
| TC-03 | End-to-end checkout & stock deduction | POS `POST /api/sales` returns `201 Created` with accurate totals/change; Inventory deducts exact quantities and logs `SALE` movements. | `BEV-001` (-2), `SNK-001` (-1); `SALE` logged | **PASSED** |
| TC-04 | Low-stock alert propagation | Selling `BEV-003` (at/below reorder level 10) returns `low_stock_alerts` in POS response. | Alert returned for `BEV-003` | **PASSED** |
| TC-05 | Insufficient stock atomic rollback | Cart with valid `BEV-001` (qty 2) + invalid `SNK-003` (qty 999) returns `409 Conflict`; `BEV-001` unchanged and 0 new sales saved. | Returned `409`; no partial deduction | **PASSED** |
| TC-06 | Void sale & stock restoration | Voiding completed sale via `POST /api/sales/{id}/void` marks sale `VOIDED` and restores Inventory stock. | Stock restored to baseline | **PASSED** |
| TC-07 | Restock synchronization | Restocking `SNK-003` (+5) in Inventory immediately reflects in POS `GET /api/catalog`. | POS catalog updated immediately | **PASSED** |
| TC-08 | Inventory service offline handling | When the live Inventory process is stopped, POS `GET /api/catalog` and `POST /api/sales` return `503 Service Unavailable`. | Returned `503` cleanly | **PASSED** |

## 3.2 Latest Pytest Execution Output
```text
8 passed in 19.89s (tests/test_integration.py)
```
