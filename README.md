# NEXORA — AI Product Intelligence for Industrial Commerce

**Turn messy supplier catalogues (CSV/XLSX) into structured, validated, commerce-ready product records using FastAPI, Gemini structured output, Pydantic and MongoDB.**

🔗 **Live frontend:** https://nexora-ai-opal-tau.vercel.app/

> **Honest status:** the live site is the React frontend only. Pages marked
> **Sample data** show illustrative records. The real pipeline (upload → Gemini
> extraction → validation → MongoDB → delivery CSV) runs when you start the
> FastAPI backend locally — see [Run locally](#run-locally). A hosted backend is
> planned (see [Roadmap](#roadmap)).

---

## What it does

1. **Ingest** — validate file type and size, parse CSV/XLSX with Pandas, profile columns, empty columns and duplicates.
2. **Map** — map supplier headers to product fields with deterministic rules (exact match + curated aliases). Unclear headers are marked `AMBIGUOUS`, never guessed.
3. **Extract** — send each row to Gemini with a **Pydantic JSON schema** as the response format, so the model must return a valid `Product`. Deterministic mappings override the model's output.
4. **Validate** — required-field checks, confidence score, `VALID` / `NEEDS_REVIEW` status.
5. **Store** — save to MongoDB (async PyMongo). If the database is down, rows still process and the run reports why nothing was saved.
6. **Deliver** — export a flat delivery-format CSV.

Failures are recorded per row. The pipeline never turns a failed row into a fake success.

## Architecture

```mermaid
flowchart LR
    UI[React + TanStack Start<br/>Vercel] -->|REST / JSON| API[FastAPI]
    API --> ING[Ingest<br/>Pandas]
    ING --> MAP[Map columns<br/>rules + aliases]
    MAP --> EXT[Extract<br/>Gemini + Pydantic schema]
    EXT --> VAL[Validate<br/>quality score]
    VAL --> DB[(MongoDB)]
    VAL --> CSV[Delivery CSV]
```

## Tech stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript (strict), TanStack Start/Router, Vite, Tailwind CSS 4, shadcn/ui (Radix), Recharts |
| Backend | Python 3.11, FastAPI, Pydantic v2, Pandas, openpyxl |
| AI | Google Gemini (`google-genai`) with schema-constrained JSON output |
| Database | MongoDB (PyMongo async client) |
| Hosting | Vercel (frontend) |

## Run locally

**Prerequisites:** Node.js 20+, Python 3.11+, optionally MongoDB (local or Atlas free tier) and a free Gemini API key.

```powershell
# 1) Backend (terminal 1)
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # then set GEMINI_API_KEY and MONGODB_URI
uvicorn app.main:app --reload --port 8000

# 2) Frontend (terminal 2, repo root)
npm install
npm run dev                   # http://localhost:8080 — talks to http://127.0.0.1:8000
```

API docs: http://127.0.0.1:8000/docs

To point a deployed frontend at a hosted backend, set `VITE_API_BASE` (for example in Vercel → Project → Environment Variables). Without it, the production build shows a "Backend not connected" notice instead of calling `localhost`.

## Test

```powershell
# Backend checks (offline: Gemini and MongoDB tests skip automatically if not configured)
cd backend
python tests\validate_ingestion.py
python tests\validate_mapping.py
python tests\validate_extraction.py
python tests\validate_pipeline.py

# Frontend
npm run lint
npx tsc --noEmit
npm run build
```

## Results

Every number here is produced by a script in this repo and saved under [`results/`](results/).

| Metric | Value | Source |
|---|---|---|
| Pipeline throughput, simulated 200 ms LLM latency, 50 rows, sequential | 4.80 records/s (before), 4.93 records/s (after Phase 0) | [`scripts/benchmark.py`](scripts/benchmark.py) → `results/benchmark_*.json` |

The extractor in the benchmark is **simulated** (`time.sleep`), not a real Gemini call. That makes runs repeatable and free. Accuracy and quality metrics will be added by the evaluation script (Phase 3).

Re-run: `backend\.venv\Scripts\python.exe scripts\benchmark.py --label mine`

## Roadmap

- [x] **Phase 0** — fix MongoDB persistence, non-blocking pipeline, XLSX in the pipeline, honest UI, remove committed virtualenv
- [ ] **Phase 1** — pytest + ruff/black, Docker, GitHub Actions CI, hosted backend (Render free tier + MongoDB Atlas free)
- [ ] **Phase 2** — clear pipeline stages, real LOV/UOM normalization, data-quality report per run
- [ ] **Phase 3** — evaluation script → `results/metrics.json`
- [ ] **Phase 4** — async batched Gemini calls with rate limiting; before/after benchmark
- [ ] **Phase 5** — PostgreSQL analytics layer (SQLAlchemy, Alembic, analytics SQL)
- [ ] **Phase 6** — EDA notebook, Excel export, Metabase dashboard
- [ ] **Phase 7** — Airflow DAG orchestration
- [ ] **Phase 8** — event-driven ingestion (S3 → SQS on LocalStack, Terraform)
- [ ] **Phase 9** — "Ask your catalogue" RAG with citations
- [ ] **Phase 10** — frontend on live data everywhere, final docs

Design decisions are recorded in [`docs/DECISIONS.md`](docs/DECISIONS.md).

---

Frontend scaffolded with [Lovable](https://lovable.dev); changes pushed to `main` sync back to the Lovable editor.
