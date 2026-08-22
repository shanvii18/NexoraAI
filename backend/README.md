# NEXORA Backend

FastAPI backend for **NEXORA Product Intelligence** — the API layer that will sit between the React frontend and downstream services (file ingestion, Gemini extraction, MongoDB, and more).

This version includes a MongoDB connection layer (PyMongo async) and health checks. Product schemas, Gemini, and file upload are not implemented yet.

## Prerequisites

- Python 3.11 or newer
- `pip` (included with Python)

Check your version:

```powershell
python --version
```

## Project layout

```text
backend/
├── app/
│   ├── main.py              # FastAPI app entry point
│   ├── api/routes/          # HTTP endpoints (health, products, …)
│   ├── core/                # Configuration and shared utilities
│   ├── models/              # Pydantic schemas (future)
│   └── services/            # Business logic (future)
├── requirements.txt
├── .env.example
└── README.md
```

## Setup

From the repository root:

```powershell
cd backend
```

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

Copy the environment template and set your MongoDB values:

```powershell
copy .env.example .env
```

Required variables for the database layer:

| Variable | Description | Example |
|----------|-------------|---------|
| `MONGODB_URI` | MongoDB connection string | `mongodb://localhost:27017` |
| `MONGODB_DATABASE` | Database name used by NEXORA | `nexora` |

For [MongoDB Atlas](https://www.mongodb.com/cloud/atlas), use the connection string from your cluster dashboard (include username, password, and options).

The backend uses **PyMongo's native `AsyncMongoClient`** (not Motor) so async database calls run directly through the official driver without an extra compatibility layer.

## Run the server

Make sure your virtual environment is active and you are inside the `backend` folder:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- `--reload` restarts the server when you change code (development only).
- API base URL: `http://127.0.0.1:8000`

## Test the health endpoints

In a second terminal (or a browser):

```powershell
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/health/db
```

Expected responses:

```json
{"status":"ok","service":"nexora-backend"}
```

When MongoDB is running and reachable:

```json
{"status":"ok","database":"connected"}
```

When MongoDB is unavailable (app still runs; endpoint returns HTTP 503):

```json
{"status":"error","database":"disconnected","detail":"..."}
```

Interactive API docs (built into FastAPI):

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## Planned architecture (not implemented yet)

```text
Frontend (React/TanStack)
        ↓
FastAPI backend          ← you are here
        ↓
File ingestion (CSV/XLSX)
        ↓
Product extraction
        ↓
Gemini structured JSON
        ↓
Pydantic validation
        ↓
LOV/UOM normalization
        ↓
MongoDB                ← connection layer implemented
        ↓
Frontend/API response
```

Future route and service modules will be added under `app/api/routes/` and `app/services/` without changing the overall layout.
