# MetroMart — Integrated Point of Sale (POS) & Inventory Management System

## Overview
A live, two-service retail integration solution for a minimart (**MetroMart**) built with **Python (FastAPI)**, **SQLite (WAL mode)**, and **HTML/CSS/JavaScript**:
- **System A — MetroMart Inventory (`http://127.0.0.1:8001`):** Master product catalog (44 minimart items across 7 categories), stock control, low-stock alerts, restocking, and stock movement audit log (`inventory.db`).
- **System B — MetroMart POS (`http://127.0.0.1:8002`):** Cashier register UI with quick-cash tendered chips, cart & discount/change calculation, printable thermal-style receipts, transaction history, and voiding (`pos.db`).

## Quick Start
```bash
python run.py
```
Then open:
- Inventory Admin UI: `http://127.0.0.1:8001`
- POS Terminal UI: `http://127.0.0.1:8002`

## Run Integration Tests
```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_integration.py -v
```

## Project Stages & Documentation
Browse each stage of the system directly in the repository:
1. **Requirements:** [docs/01_requirements.md](docs/01_requirements.md)
2. **Architecture & Diagrams:** [docs/02_architecture.md](docs/02_architecture.md)
3. **Prototype:** [inventory_service/](inventory_service/) & [pos_service/](pos_service/)
4. **Test Cases & Results:** [docs/03_test_cases_and_results.md](docs/03_test_cases_and_results.md) & [tests/test_integration.py](tests/test_integration.py)
5. **Technical Documentation:** [docs/04_technical_documentation.md](docs/04_technical_documentation.md)
6. **Presentation Slides:** [docs/05_presentation_slides.md](docs/05_presentation_slides.md)
