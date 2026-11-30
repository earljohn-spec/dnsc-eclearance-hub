# Davao del Norte State College (DNSC) - e-Clearance Hub

A centralized, automated clearance aggregation system for Davao del Norte State College (DNSC) that replaces paper clearance forms with a multi-office digital hub.

Built for **IT312 - Systems Integration and Architecture (Track A)**.

---

## 1. System Overview

The DNSC e-Clearance Hub integrates data across four institutional offices:

1. **Registrar's Office**: REST API golden record master list with transient HTTP 503 backoff and Leave of Absence (LOA) hold gating.
2. **Library**: HMAC-SHA256 verified XML file drops with multi-card fine/book aggregation and defensive XML parsing.
3. **Accounting Office**: HMAC-SHA256 verified CSV balance drops with currency sanitization.
4. **Office of Student Affairs (OSA)**: Direct authenticated REST API sign-offs with Role-Based Access Control (RBAC).

---

## 2. Environment Variables

Configure your local environment by copying `.env.example` to `.env`:

| Variable | Description |
| :--- | :--- |
| DATABASE_URL | SQLite connection URL (WAL mode enabled automatically) |
| JWT_SECRET_KEY | Cryptographic secret key for HS256 clearance slip signatures |
| JWT_ALGORITHM | Algorithm header for clearance tokens (HS256) |
| STARTER_HMAC_KEY | Shared secret key for verifying CSV and XML drop manifests |
| REGISTRAR_API_URL | Upstream Registrar REST API endpoint URL |
| REGISTRAR_API_KEY | Authentication key sent via `X-API-Key` header |
| DROP_FOLDER_PATH | Local directory containing HMAC-signed batch drops |
| NAGER_DATE_BASE_URL | Nager.Date API endpoint for Philippine public holidays |

> **Security Note:** Never commit your live `.env` file to source control.

---

## 3. Installation & Setup

### Prerequisites
- Python 3.12 (64-bit)
- PowerShell (Windows 10/11)

### Setup Virtual Environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

```

---

## 4. Running the System

### Option A: One-Click Launch
- Launches the Registrar Mock API (port 8001), seeds drop files, and starts the FastAPI Hub (port 8000):
```powershell
.\start_servers.ps1

```

###  Option B: Manual Service Launch
- Terminal 1 — Registrar Mock API:
```powershell
python IT312_Final_Project_Starter_Kit\registrar_mock_api.py

```

- Terminal 2 — FastAPI Hub Server:
```powershell
uvicorn api.main:app --reload --port 8000

```

---

## 5. Web Client UI & API Access
- **Single-Page Web Client UI:** Open http://127.0.0.1:8000/ in your browser.
    - Role Tabs: Student Clearance Inquiry, Staff Sign-Off Queue, Counter Verifier (QR/Slip), Admin Pipeline Control.
- **Interactive API Documentation (Swagger):** http://127.0.0.1:8000/docs
- **Health Check:** http://127.0.0.1:8000/health

---

## 6. Running Ingestion Pipelines & Schedulers

### Trigger Full Pipeline via REST API
```powershell
curl.exe -X POST "http://127.0.0.1:8000/admin/trigger-import?poll_registrar=true" -u "registrar_admin:RegAdmin!2025"

```

### Run Standalone Scheduled Ingestion & Hold Summary
```powershell
# Single run with Registrar polling
python scheduler.py --once

# Single run with drop folder files only
python scheduler.py --once --no-registrar

# Continuous background daemon (e.g., every 5 minutes)
python scheduler.py --interval 300

```

---

### 7. Running the Automated Test Suite
- Run the full pytest suite (22 unit, integration, and trap tests):
```powershell
python -m pytest -v

```

---
