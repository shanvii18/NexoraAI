# NEXORA — AI Product Intelligence for Industrial Commerce

**Turn messy supplier catalogues (CSV/XLSX) into clean, validated, commerce-ready product records. AI extracts, rules verify, humans decide.**

🔗 **Live app:** https://nexora-ai-opal-tau.vercel.app/ · 📖 **The story:** [`/story`](https://nexora-ai-opal-tau.vercel.app/story)

> Pages show a **"Sample data"** badge whenever the backend is not connected.
> With the backend running (locally or on Render, see [docs/DEPLOY.md](docs/DEPLOY.md)),
> every page shows real records from MongoDB.

---

## The problem

A distributor selling pumps, valves and motors receives product data from many
suppliers, each in its own spreadsheet. The same fact arrives as `120 volts`,
`120V` or `115 Volt`. Part numbers sit under `MPN`, `Mfr Part #` or
`Manufacturer Part Number`. Some rows have no manufacturer at all. Someone has
to clean all of this by hand before a product can be sold online.

NEXORA automates the cleanup and sends **only the hard cases** to a person,
with the exact reason and the original supplier row as evidence.

## What it does

| Step | Who | What happens |
|---|---|---|
| **Ingest** | Rules | Validate type/size, parse CSV/XLSX (Pandas), skip exact duplicate rows |
| **Map** | Rules | Map supplier headers to one schema (exact + curated aliases; unclear ones marked `AMBIGUOUS`) |
| **Extract** | AI | Gemini returns JSON constrained to a **Pydantic schema**; invalid output is rejected |
| **Normalize** | Rules | `3 horsepower → 3 hp`, `1-1/2 in → 1.5 in`, `600 psi WOG → 600 psi`; units checked against the attribute |
| **Validate** | Rules | Missing identity fields → `NEEDS_REVIEW`; bad units → `WARNING`; else `VALID` |
| **Review** | Human | Approve / correct / reject in the Review Queue; saved with an audit record |
| **Deliver** | Rules | Export approved records as delivery CSV or full JSON |

### Features
- **One-click demo:** a realistic messy sample catalogue (fictional brands) built into the Ingestion page.
- **Before → After** view on every product: the supplier row as uploaded next to the clean record.
- **Review Queue** with Approve, Edit & approve, and Reject, persisted with `previous_status`, corrections, note and timestamp.
- **Live dashboard** computed from the database: status mix, required-field completion, UOM compliance, review rate, recent runs.
- **Resilient AI calls:** model fallback chain (retired model 404 → next model; 429/503 → exponential backoff; bad key → fail fast) and bounded concurrency.
- **Honest failure handling:** a failed row is reported as failed, never turned into a fake product. If the database is down, rows still process and the run says why nothing was saved.

## Architecture

```mermaid
flowchart LR
    UI["React 19 + TanStack Start<br/>(Vercel)"] -->|REST / JSON| API["FastAPI<br/>(Docker, Render)"]
    API --> ING["Ingest + dedupe<br/>Pandas"]
    ING --> MAP["Map columns<br/>rules + aliases"]
    MAP --> EXT["Extract<br/>Gemini + Pydantic schema<br/>asyncio, Semaphore(4)"]
    EXT --> NORM["Normalize units<br/>rule engine"]
    NORM --> VAL["Validate<br/>status + reasons"]
    VAL --> DB[("MongoDB<br/>products, pipeline_runs")]
    DB --> REV["Review Queue<br/>approve / correct / reject"]
    DB --> EXP["Export<br/>CSV / JSON"]
    DB --> STATS["/api/stats<br/>dashboard"]
```

## Tech stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript (strict), TanStack Start / Router / Query, Vite, Tailwind CSS 4, shadcn/ui (Radix) |
| Backend | Python 3.11, FastAPI, Pydantic v2, Pandas, openpyxl, asyncio |
| AI | Google Gemini (`google-genai`), schema-constrained JSON output |
| Database | MongoDB (async PyMongo), Atlas free tier in production |
| DevOps | Docker, Docker Compose, GitHub Actions CI, Render (API), Vercel (frontend) |

## Run locally (Windows PowerShell)

**Option A: Docker (MongoDB + API in one command)**

```powershell
copy backend\.env.example backend\.env      # then set GEMINI_API_KEY
docker compose up --build                   # API on http://localhost:8010/docs
npm install
npm run dev                                 # http://localhost:8080
```

**Option B: Python directly**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env                       # set GEMINI_API_KEY and MONGODB_URI
uvicorn app.main:app --reload --port 8010
```

The backend uses port **8010** so it doesn't clash with other local projects on 8000.

**Deploy for free:** see [docs/DEPLOY.md](docs/DEPLOY.md) (Render + MongoDB Atlas + Vercel, no credit card).

## Test

```powershell
cd backend
python tests\validate_ingestion.py
python tests\validate_mapping.py
python tests\validate_extraction.py     # Gemini fallback logic tested with a fake client
python tests\validate_pipeline.py       # MongoDB tests skip if no database is running
python tests\validate_features.py       # normalizer, review, stats, export

cd ..
npm run lint; npx tsc --noEmit; npm run build
```

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs all of the above on every push, against a real MongoDB service container, and also builds and smoke-tests the Docker image.

## Results

Every number here is produced by a script in this repo and saved in [`results/`](results/).

| Metric | Before | After | Source |
|---|---|---|---|
| Pipeline throughput, 50 rows, simulated 200 ms LLM latency | 4.80 rows/s (sequential) | **18.53 rows/s** (4 concurrent) | [`scripts/benchmark.py`](scripts/benchmark.py) → `results/benchmark_before.json`, `results/benchmark_after.json` |
| Unit normalization test cases | — | 18 / 18 pass | `backend/tests/validate_features.py` |
| Sample catalogue (14 rows) | — | 13 processed, 1 duplicate skipped; 10 VALID, 2 NEEDS_REVIEW, 1 WARNING | `validate_features.py` (offline extractor) |

The benchmark's extractor is **simulated** (`time.sleep`), not a real Gemini call, so runs are repeatable and free. Real Gemini calls take several seconds per row on the free tier (not yet benchmarked by a script), which is why bounded concurrency matters.

Re-run: `backend\.venv\Scripts\python.exe scripts\benchmark.py --label mine`

## Roadmap

- [x] Fix persistence, non-blocking async pipeline, honest UI, retired-model fallback
- [x] Unit normalization, review workflow, live dashboard, export, Docker, CI, deploy config
- [ ] Evaluation script with a labelled dataset → `results/metrics.json` (Evaluation page still shows sample data)
- [ ] PostgreSQL analytics layer (SQLAlchemy, Alembic, analytics SQL) + Metabase dashboard
- [ ] Airflow DAG orchestration; event-driven ingestion (S3 → SQS on LocalStack, Terraform)
- [ ] "Ask your catalogue" RAG with cited product IDs

Design decisions: [`docs/DECISIONS.md`](docs/DECISIONS.md)

---

Frontend scaffolded with [Lovable](https://lovable.dev); changes pushed to `main` sync back to the Lovable editor.
