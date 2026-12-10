# MetroMart — Integrated Point of Sale (POS) & Inventory Management System

**Course:** INTE 301 – System Integration and Architecture 1  
**Activity:** Machine Experiment No. 8 (Final Integration Project)  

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

## Documentation & Deliverables
- [Requirements Specification](docs/01_requirements.md)
- [Architecture & Diagrams](docs/02_architecture.md)
- [Test Cases & Results](docs/03_test_cases_and_results.md)
- [Technical Documentation](docs/04_technical_documentation.md)
- [Presentation Outline](docs/05_presentation_slides.md)
- [Machine Experiment No. 8 Report (PUP Template)](docs/INTE301_Machine_Experiment_8_Report.md)
