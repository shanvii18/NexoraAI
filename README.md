# NEXORA

## AI-Powered Product Intelligence for Industrial Commerce

NEXORA transforms messy supplier catalogues into structured, normalized, validated, and commerce-ready product data.

Industrial suppliers often provide product information across inconsistent CSV/XLSX files with different naming conventions, units, attribute structures, missing values, and technical terminology. NEXORA acts as an intelligence layer between raw supplier data and downstream commerce systems.

**Raw Supplier Data → AI Extraction → Normalization → Validation → Human Review → Commerce-Ready Data**

🔗 **Live app:** https://nexora-ai-opal-tau.vercel.app/ · 📖 **The story:** [`/story`](https://nexora-ai-opal-tau.vercel.app/story)

> Pages show a **"Sample data"** badge whenever the backend is not connected.
> With the backend running (locally or on Render, see [docs/DEPLOY.md](docs/DEPLOY.md)),
> every page shows real records from MongoDB.

---

## Problem

Industrial product catalogues are difficult to use directly because product information is rarely standardized.

A single catalogue may contain:

* Different names for the same attribute (`MPN`, `Mfr Part #`, `Manufacturer Part Number`)
* Inconsistent units of measurement (`120 volts`, `120V`, `115 Volt`)
* Missing or incomplete specifications
* Free-text technical descriptions
* Supplier-specific terminology
* Different column structures across files
* Duplicate rows

This creates a significant data-quality bottleneck for industrial commerce platforms.

Manual cataloguing and attribute mapping are slow, difficult to scale, and prone to inconsistencies.

NEXORA addresses this problem by automating the transformation from raw supplier data into structured product records while sending **only the hard cases** to a person, with the exact reason and the original supplier row as evidence.

---

## Solution

NEXORA provides an end-to-end pipeline that processes supplier catalogues and converts them into standardized product records.

| Step | Who | What happens |
|---|---|---|
| **Ingest** | Rules | Validate type/size, parse CSV/XLSX (Pandas), skip exact duplicate rows |
| **Map** | Rules | Map supplier headers to one schema (exact + curated aliases; unclear ones marked `AMBIGUOUS`) |
| **Extract** | AI | Gemini returns JSON constrained to a **Pydantic schema**; invalid output is rejected |
| **Normalize** | Rules | `3 horsepower → 3 hp`, `1-1/2 in → 1.5 in`, `600 psi WOG → 600 psi`; units checked against the attribute |
| **Validate** | Rules | Missing identity fields → `NEEDS_REVIEW`; bad units → `WARNING`; else `VALID` |
| **Review** | Human | Approve / correct / reject in the Review Queue; saved with an audit record |
| **Deliver** | Rules | Export records as delivery CSV or full JSON |

The system combines AI-based extraction with deterministic normalization and validation rules rather than treating generated AI output as automatically trustworthy.

---

# Key Capabilities

## 1. Catalogue Ingestion

NEXORA accepts supplier catalogues in **CSV** and **XLSX** (up to 25 MB). The Ingestion page profiles the file (rows, columns, sample values) before enrichment starts, and a one-click **sample catalogue** (fictional brands, realistic mess) lets anyone try it.

## 2. AI-Powered Attribute Extraction

Technical product information can be buried inside supplier descriptions or inconsistently structured columns. NEXORA uses Gemini with **schema-constrained output** (the response must match a Pydantic model) to turn each supplier row into a structured product record.

```text
Supplier Data
"Heavy duty stainless steel valve, DN50, pressure rating 16 bar"
              ↓
Structured Product
Product Type: Valve · Material: Stainless Steel · Nominal Diameter: DN50 · Pressure Rating: 16 bar
```

AI calls are resilient: a retired model (404) falls through to the next model in a fallback chain, rate limits (429/503) get exponential backoff, a bad key fails fast, and rows run with bounded concurrency (`asyncio.Semaphore`).

## 3. UOM Normalization

The same measurement arrives spelled many ways. A deterministic rule engine rewrites values into one canonical form and **checks the unit makes sense for the attribute**:

```text
"230V"           → 230 V
"3 horsepower"   → 3 hp
"1-1/2 in"       → 1.5 in
Voltage = "2 in" → flagged (wrong unit for a voltage)
```

It never guesses: text it does not recognise is left unchanged and reported.

## 4. Validation Engine

AI-generated data is not automatically considered valid. Each record gets a status with reasons:

* `NEEDS_REVIEW`: required identity fields (e.g. manufacturer, part number) missing, including values the AI filled in where the supplier left the field blank (provenance rule)
* `WARNING`: unrecognised or wrong units
* `VALID`: everything checks out

This creates a separation between **AI generation** and **data trust**.

## 5. Confidence and Evidence

Every product keeps the **original supplier row**. The product page shows a **Before → After** view (supplier row as uploaded next to the clean record), plus per-attribute confidence and validation messages.

## 6. Human Review

Flagged records are routed to the **Review Queue**, where a reviewer can **Approve**, **Edit & approve** (correct identity fields), or **Reject**. Every decision is stored with `previous_status`, corrections, note and timestamp.

## 7. Product Intelligence Dashboard

Computed live from the database: status mix, required-field completion, UOM compliance, review rate, average confidence and recent pipeline runs.

## 8. Search and Product Exploration

Search (also from the header, `Ctrl+K`), filter by status and page through processed products.

## 9. Export

Export **CSV** (delivery format) or **JSON** (full records), filtered to approved, needs-review or all products.

## 10. Ask your catalogue (RAG)

Ask in plain English ("Which pumps weigh under 30 kg?", "What is the lightest motor?"). Answers come only from your enriched products and cite them.

- **Retrieval:** BM25 keyword search + `gemini-embedding-001` vectors (free tier), merged with reciprocal rank fusion. Vectors are cached in MongoDB.
- **Numbers are handled by code, not the LLM:** "under 30 kg", "above 1 kW" and "115 V or less" become unit-converted filters; "lightest" / "highest pressure" become a sort, and code picks the winner. The LLM only decides which products are the right kind.
- **LangGraph workflow:** plan → retrieve (a LangChain retriever) → answer → check. The check removes any cited product that retrieval did not return and retries once if the answer cites nothing. If nothing matches the filters, the answer comes without an LLM call.
- **Optional LangSmith tracing** (free plan) via two environment variables.

## 11. Sign-in, roles and rate limits

- **JWT sign-in** with three roles: *viewer* (read, ask), *reviewer* (+ run enrichment, approve/reject), *admin* (+ manage users). Passwords are hashed with salted scrypt.
- **Audit trail:** every review records who approved or rejected the product.
- **Rate limits per client IP** on everything that spends AI quota, plus sign-in attempts (HTTP 429 with `Retry-After`).
- Off by default for local development; on for the hosted demo, which shows a public demo reviewer account on the sign-in page.

## 12. Catalogue agent (tool calling)

For questions RAG cannot answer in one retrieval ("How many products need review?", "What voltage does the most powerful motor run on?") there is an **Agent** mode on the Ask page.

- **Gemini function calling** over six typed tools: `search_catalogue`, `get_product`, `count_products`, `list_products`, `compare_products`, `final_answer`. Counting, grouping and unit-aware comparison run in Python.
- **LangGraph loop** model ⇄ tools, capped at 8 steps, with one nudge if the model stops without calling `final_answer`.
- **Grounding check:** the final answer may only cite products a tool actually returned. The UI shows the full tool trace.

## 13. Queue mode: S3 → SQS → workers (optional)

For large or many catalogues, `POST /api/jobs` stores the file in **S3**, puts a message on **SQS** and returns `202` with a job id at once. Any number of workers (`python -m app.worker`) take messages from the queue, run the pipeline and record the result. Clients poll `GET /api/jobs/<id>`.

- **At-least-once safe:** a message is deleted only after success. A failure is retried by SQS, and after 3 deliveries it moves to a **dead-letter queue**. A duplicate delivery of a finished job is skipped.
- **Infrastructure as code:** [`infra/terraform`](infra/) defines the bucket (private, encrypted, uploads expire), queue, DLQ and a least-privilege IAM policy. CI runs `terraform fmt` and `validate`.
- **Tested locally only:** the code uses boto3 with the endpoint from `AWS_ENDPOINT_URL`. It is tested in CI against **moto** (in-process AWS emulator) and is written to run on **LocalStack** through the same setting (not yet run on LocalStack); it is not deployed to AWS. Off by default; the normal `/api/pipeline/run` path is unchanged.

## 14. SQL analytics (PostgreSQL)

MongoDB stays the system of record. A sync job flattens enriched products into three PostgreSQL tables (`products`, `product_attributes`, `product_issues`) so that reporting is plain SQL.

- **SQLAlchemy Core schema + Alembic migrations** (`backend/migrations`). A check fails CI if the migration and the schema drift apart.
- **Idempotent sync:** `python -m app.analytics.sync` replaces each product's rows in one transaction, so it can run after every pipeline run.
- **[`sql/analytics.sql`](sql/analytics.sql):** validation status per brand, attribute fill rate, top validation issues, confidence bands, reviewer activity and the review backlog. CI runs every query against a real PostgreSQL 16 service and SQLite and checks the answers.

```powershell
docker compose --profile analytics up -d postgres
cd backend
$env:ANALYTICS_DATABASE_URL="postgresql+psycopg://nexora:nexora@localhost:5432/nexora_analytics"
.venv\Scripts\alembic.exe upgrade head
.venv\Scripts\python.exe -m app.analytics.sync
```

## 15. Controlled vocabulary (labels and brands)

The same thing arrives under different names: `Max pressure` / `Maximum Pressure`, `BlueRidge` / `BlueRidge Pumps`.

- **Labels** are standardized automatically for reporting: abbreviations are expanded and a small synonym table is applied. Distinct quantities stay apart (`Coil Voltage` ≠ `Voltage`). The original label stays on the product as evidence.
- **Brands are identity data, so nothing is merged automatically.** `GET /api/vocabulary/suggestions` proposes merges: same manufacturer and one name extends the other, or names that differ only in case, punctuation or a legal suffix. A reviewer approves on the Review page. The approved alias then updates stored products (each records a warning) and applies to every future run.
- Tested end to end on the sample catalogue: run → suggestion → approve → stored product updated → next run uses the alias.

## 16. Never a dead end: provider fallback

Free AI tiers run out of quota and the free API server sleeps, so every step has a fallback.

| What fails | What happens instead |
|---|---|
| Gemini (quota, overload, bad key) during extraction | The same row is extracted by **Groq** (free tier, Llama 3.3 70B), validated against the same Pydantic schema. If both fail, the row is reported as failed; nothing is invented. |
| Gemini while answering a question | Groq answers. If Groq also fails, an extractive answer lists the best-matching products (no LLM). |
| The agent (Gemini function calling) | The question is answered by the RAG workflow above, in the same response shape. |
| Embeddings | Search uses keyword ranking only. |
| The API is asleep or unreachable | The UI shows "Getting things ready…" and reconnects on its own every 20 s. Errors are shown in plain language, never as raw technical messages. |

With a backup configured, Gemini gets one attempt per model instead of several, so switching to Groq takes seconds, not minutes. Tested offline in `tests/validate_fallback.py`: both API endpoints answer with HTTP 200 even when no LLM is reachable.

## How large a catalogue can it handle?

| Limit | Value | Where it comes from |
|---|---|---|
| File size | 25 MB per upload | `MAX_UPLOAD_SIZE_BYTES` |
| Rows per run | 200 by default, 50 on the free public demo | `MAX_ROWS_PER_RUN` (raise it for your own deployment) |
| Our own code (parse, map, normalize, validate), no LLM | **10,000 rows in 9.1 s (1,101 rows/s)**; 2,000 rows in 1.7 s | `scripts/benchmark.py --rows 10000 --latency-ms 0` → [`results/benchmark_capacity_10000.json`](results/benchmark_capacity_10000.json) (persistence off) |
| The LLM step | One Gemini call per row, 4 at a time. At the measured free-tier median of 7.5-8 s per call, that is about **0.5 rows/s, so 1,000 rows take about 35 minutes** | `results/metrics.json` latency × `PIPELINE_CONCURRENCY` |

**So the bottleneck is the LLM, not the code.** On the free tier, the daily request quota runs out long before the code does: in this project it ran out after roughly 55 calls in one day. Ways to process large catalogues:
- Split them into runs of up to `MAX_ROWS_PER_RUN`.
- Use queue mode to spread runs across workers (5.43× with 8 workers, simulated).
- Use a paid Gemini tier.
- Next step in code: send several rows per LLM call.

---

# Architecture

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
    DB --> RAG["Ask: hybrid RAG<br/>BM25 + embeddings, LangGraph"]
    DB --> AGENT["Agent: Gemini tool calling<br/>LangGraph loop"]
    DB -.->|sync| PG[("PostgreSQL<br/>analytics SQL")]
    API -.->|queue mode| S3[("S3 upload")] -.-> SQS["SQS + DLQ"] -.-> W["Workers<br/>python -m app.worker"] -.-> EXT
```

Dashed paths are optional (off by default). Deeper walkthrough: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

# Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript (strict), TanStack Start / Router / Query, Vite, Tailwind CSS 4, shadcn/ui (Radix), Lucide Icons |
| Backend | Python 3.11, FastAPI, Pydantic v2, Pandas, openpyxl, asyncio |
| AI | Google Gemini API (`google-genai` SDK): schema-constrained JSON, function calling, `gemini-embedding-001`; Groq (Llama 3.3) as backup |
| RAG / agents | LangGraph workflows, LangChain retriever interface, optional LangSmith tracing, BM25 + vector hybrid search (NumPy) |
| Security | JWT (PyJWT), scrypt password hashing, role-based access, per-IP rate limiting |
| Database | MongoDB (async PyMongo; Atlas free tier in production); PostgreSQL analytics copy (SQLAlchemy, Alembic) |
| Cloud | AWS S3 + SQS via boto3 (tested on moto, LocalStack-compatible), Terraform |
| DevOps | Docker, Docker Compose, GitHub Actions CI (MongoDB + PostgreSQL service containers, Terraform validate), Render (API), Vercel (frontend) |

---

# Project Structure

```text
NexoraAI/
├── backend/
│   ├── app/
│   │   ├── api/routes/      # health, pipeline, ask (RAG + agent), auth, jobs (queue mode)
│   │   ├── agent/           # catalogue tools + LangGraph tool-calling loop
│   │   ├── analytics/       # SQL schema + Mongo -> SQL sync
│   │   ├── cloud/           # S3 / SQS wrappers, job records, worker logic
│   │   ├── core/            # config, database, security (JWT, scrypt), rate_limit, tracing
│   │   ├── models/          # Pydantic models: ingestion, mapping, product, user
│   │   ├── rag/             # documents, filters, hybrid retrieval, LangGraph RAG workflow
│   │   ├── services/        # ingestion, column_mapper, gemini, normalizer, validation, pipeline, repository, users
│   │   ├── worker.py        # queue worker: python -m app.worker
│   │   └── main.py
│   ├── migrations/          # Alembic (analytics tables)
│   ├── tests/               # validate_*.py check scripts (run in CI)
│   ├── Dockerfile
│   └── requirements*.txt
├── src/
│   ├── components/          # layout, dashboard, shadcn/ui
│   ├── lib/                 # api.ts (HTTP client), live-data.ts (React Query hooks)
│   └── routes/              # index (dashboard), story, ingestion, products, review, ask, login, evaluation, export, settings
├── public/samples/          # sample supplier catalogue
├── eval/                    # extraction eval + rag/ and agent/ question sets, scoring + tests
├── scripts/                 # benchmark, scaling_benchmark, analytics_report → results/
├── results/                 # metrics, predictions, benchmark and scaling outputs, archived runs
├── infra/terraform/         # S3, SQS + DLQ, IAM policy (LocalStack by default)
├── sql/analytics.sql        # reporting queries over the PostgreSQL copy
├── docs/                    # ARCHITECTURE, DECISIONS, DEPLOY, INTERVIEW_PREP
├── docker-compose.yml
├── render.yaml
└── .github/workflows/ci.yml
```

---

# End-to-End Example

The built-in sample catalogue (`public/samples/riverside_supply_catalogue.csv`, 14 rows) contains mixed units, one exact duplicate, a row with no manufacturer and a row with no part number.

| Stage | Result |
|---|---|
| Ingest | 14 rows read, 1 exact duplicate skipped |
| Extract + Normalize | 13 products, e.g. `230V → 230 V`, `3 horsepower → 3 hp` |
| Validate | 10 `VALID`, 2 `NEEDS_REVIEW` (missing identity field), 1 `WARNING` (unrecognised size) |
| Review | The 3 flagged products appear in the Review Queue with reasons and the supplier row |
| Deliver | Approved products export as CSV / JSON |

---

# Design Philosophy

NEXORA is built around three principles:

* **AI proposes:** AI handles the difficult task of interpreting unstructured and inconsistent supplier information.
* **Rules verify:** deterministic normalization and validation rules provide structure and consistency around AI output.
* **Humans approve:** uncertain or invalid records are surfaced for human review instead of being silently accepted.

```text
AI Proposes → Rules Verify → Humans Approve
```

Failures are honest: a failed row is reported as failed, never turned into a fake product. If the database is down, rows still process and the run says why nothing was saved.

---

# Running Locally (Windows PowerShell)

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

## Environment Variables

See [`backend/.env.example`](backend/.env.example). The main ones:

```env
GEMINI_API_KEY=your_gemini_api_key
MONGODB_URI=mongodb://localhost:27017
# optional
AUTH_ENABLED=true                 # needs JWT_SECRET (32+ chars) and an ADMIN_EMAIL / ADMIN_PASSWORD
RATE_LIMIT_ASK_PER_MINUTE=10      # per client IP; 0 = off
GROQ_API_KEY=your_groq_api_key    # backup LLM when Gemini fails or runs out of quota
LANGSMITH_TRACING=true            # with LANGSMITH_API_KEY (free plan)
QUEUE_ENABLED=true                # S3 -> SQS -> workers; AWS_ENDPOINT_URL=http://localhost:4566 for LocalStack
ANALYTICS_DATABASE_URL=postgresql+psycopg://nexora:nexora@localhost:5432/nexora_analytics
```

Never commit real credentials; `.env` is git-ignored. On Render, `JWT_SECRET` is generated by the platform.

## Deploy for free

See [docs/DEPLOY.md](docs/DEPLOY.md): Render + MongoDB Atlas + Vercel, no credit card.

---

# API Overview

Interactive docs at `http://localhost:8010/docs`. Main endpoints:

```text
POST /api/pipeline/run              upload a catalogue and run the full pipeline
GET  /api/products                  list / search / filter products
GET  /api/products/{id}             one product with its supplier row
POST /api/products/{id}/review      approve / correct / reject
GET  /api/stats                     dashboard metrics + recent runs
GET  /api/export/delivery           CSV or JSON export
POST /api/ask                       RAG answer with cited products
POST /api/agent                     tool-calling agent answer with tool trace
POST /api/jobs, GET /api/jobs/{id}  queue mode: upload to S3, enqueue, poll status
GET  /api/vocabulary/suggestions    brand merges and label groups to standardize
GET|POST /api/vocabulary/brands     approved brand aliases (POST: reviewer)
POST /api/auth/login, POST /api/auth/signup, POST /api/auth/forgot-password, POST /api/auth/reset-password, GET /api/auth/me, GET|POST /api/auth/users
GET  /api/config                    non-secret runtime configuration
GET  /health, /health/db            liveness and database checks
GET  /health/llm                    LLM providers configured; Groq key checked (cached 10 min)
```

---

# Test

```powershell
cd backend
python tests\validate_ingestion.py
python tests\validate_mapping.py
python tests\validate_extraction.py     # Gemini fallback logic tested with a fake client
python tests\validate_pipeline.py       # MongoDB tests skip if no database is running
python tests\validate_features.py       # normalizer, review, stats, export, DB diagnostics
python tests\validate_rag.py            # retrieval, filters, LangGraph citation guard (LLM faked)
python tests\validate_auth.py           # hashing, JWT, roles, audit trail, rate limits
python tests\validate_agent.py          # tools, agent loop, grounding, step limit (model faked)
python tests\validate_cloud.py          # S3 -> SQS -> worker on moto, DLQ, idempotency
python tests\validate_analytics.py      # Alembic vs schema, sync, sql/analytics.sql answers
python tests\validate_vocabulary.py     # label standardization, brand suggestions, approval loop
python tests\validate_fallback.py       # Gemini -> Groq -> no-LLM fallbacks, keyword search fallback

cd ..
python eval\test_scoring.py               # evaluation scoring rules
npm run lint; npx tsc --noEmit; npm run build
```

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs all of the above on every push, against a real MongoDB service container, and also builds and smoke-tests the Docker image.

---

# Results

Every number here is produced by a script in this repo and saved in [`results/`](results/).

| Metric | Before | After | Source |
|---|---|---|---|
| Pipeline throughput, 50 rows, simulated 200 ms LLM latency | 4.80 rows/s (sequential) | **18.53 rows/s** (4 concurrent) | [`scripts/benchmark.py`](scripts/benchmark.py) → `results/benchmark_before.json`, `results/benchmark_after.json` |
| Unit normalization test cases | — | 18 / 18 pass | `backend/tests/validate_features.py` |
| Sample catalogue (14 rows) | — | 13 processed, 1 duplicate skipped; 10 VALID, 2 NEEDS_REVIEW, 1 WARNING | `validate_features.py` (offline extractor) |

The benchmark's extractor is **simulated** (`time.sleep`), not a real Gemini call, so runs are repeatable and free. Re-run: `backend\.venv\Scripts\python.exe scripts\benchmark.py --label mine`

### Accuracy (real Gemini, hand-labelled data)

[`eval/run_eval.py`](eval/run_eval.py) runs the real pipeline over **27 hand-labelled rows** from two catalogues. One is the demo sample; the other is a **held-out** catalogue written afterwards, with different headers and specs in free text. Details: [`eval/README.md`](eval/README.md); every mistake is listed in [`results/metrics.json`](results/metrics.json) and on the app's Evaluation page.

| Metric | Run 1 | Run 2 (latest) |
|---|---|---|
| Attribute F1, *AI only* → *AI + rules* (values in canonical form) | 74.7% → **97.8%** | 74.0% → **97.2%** |
| Status accuracy (VALID / WARNING / NEEDS_REVIEW) | 92.6% | 96.0% |
| Rows needing a human that were sent to review | 100% | 100% |
| Identity accuracy (part number, brand, manufacturer) | 100% | 100% |
| Identity values the **model** invented for a blank supplier field → left in the **final record** | 0 of 4 → 0 | 1 of 4 → 0 |
| Rows failed after all retries (free-tier rate limit) | 0 | 2 |
| Median Gemini call (free tier) | 7.5–8.1 s | about 22 s |

Both runs are scored by the current rules (`--rescore`). Two runs on the same day, with the same code and data, give different results because LLM output and free-tier latency vary. The archived run is in [`results/runs/`](results/runs/). The sample is small (one error moves a metric by about 1–4 points), so treat the numbers as indicative.

**What the evaluation caught, and the fixes it led to:**
- **The model invented a manufacturer.** In run 2 it copied the brand into a blank *manufacturer* field, so a row that needed review passed as VALID. A **provenance rule** now clears identity values whose mapped supplier column is blank, keeps the suggestion as a warning and sends the row to review. Re-scoring the same frozen outputs: status accuracy 92.0% → 96.0%, and rows sent to review 80% → 100%.
- **Weight units were never normalized.** Weights live in the schema's `physical_specifications` block, where `lbs` and `lb` both reached the output.
- **Temperature had no unit check.** A garbled `°C` from the model passed as VALID; it now raises a WARNING.

Re-score without API calls: `backend\.venv\Scripts\python.exe eval\run_eval.py --rescore`. CI does this and fails if `metrics.json` changes.

### Ask your catalogue: RAG accuracy (real Gemini, hand-labelled questions)

[`eval/rag/run_rag_eval.py`](eval/rag/run_rag_eval.py) asks **25 development** and **12 held-out** hand-written questions over the 25 products the extraction run produced. Expected products were labelled from the supplier CSVs.

| Metric | Dev run 1 | Dev run 4 (latest) | Held-out run 1 (clean) | Held-out run 2 |
|---|---|---|---|---|
| Retrieval Recall@5, keyword only → hybrid + filters | 90.4% → 95.7% | 89.6% → 94.8% | 92.7% → 100% | 92.7% → 100% |
| Answers citing exactly the right products | 86.4% | **90.9%** | **90.0%** | 90.0% |
| Citation precision / recall | 88.6% / 90.9% | 93.2% / 95.5% | 90.0% / 90.0% | 95.0% / 100% |
| Unanswerable questions answered "not in the catalogue" | 3 / 3 | 3 / 3 | 2 / 2 | 2 / 2 |
| Median Gemini answer call | 3.9 s | 1.4 s | 6.4 s | 2.4 s |

**Read with care:** the held-out questions were written and committed before the last two changes, but held-out run 1 revealed the failure those changes fixed, so **run 1 is the clean held-out number** and run 2 is not. These are 37 questions over 25 products: one question moves a percentage by 4 to 10 points.

**What the RAG evaluation caught:**
- **The LLM cannot be trusted to compare numbers.** Asked for the lightest motor, it picked 11.5 kg over 19 lb (8.6 kg), even with the kg value written next to it. Asked for the heaviest pump, it picked "46 lb" over "31 kg". Superlatives are now sorted by code after unit conversion; the model only says which products are motors.
- **My own sorting bug (run 3).** Sorting a wide pool by weight before narrowing pushed every motor out of the six results ("no motors in the catalogue"). Now: most relevant first, then sort.
- **The Gemini SDK was retrying 503s for minutes.** One answer took 248 s during a Google "high demand" spike, because the configured timeout was never passed to the client. Now one attempt per call with a 60 s timeout, and our own model fallback takes over.
- **Still failing:** a temperature question (the extraction step returned a garbled `°C`, which the validator flags as WARNING), and the model sometimes adds one "also suitable" product.

Archived runs: [`results/runs/`](results/runs/). Re-score offline: `eval\rag\run_rag_eval.py --rescore` (and `--set heldout`); CI fails if the results change.

### Catalogue agent vs RAG (real Gemini, hand-labelled questions)

[`eval/agent/run_agent_eval.py`](eval/agent/run_agent_eval.py) asks 16 questions (counts, aggregates, filters, multi-step, comparisons, unanswerable) over the same 25 products. RAG answers the same questions as the baseline. Gold answers come from the supplier CSVs or the stored pipeline output.

| Metric | RAG only | Agent (tools) |
|---|---|---|
| Questions fully correct | 5/16 (31.2%) | **16/16 (100%)** |
| LLM calls in total | 16 | 54 |
| Median Gemini time per question | 1.39 s | 6.1 s |
| Tool calls per question (mean) | - | 3.06 |

**Read with care:** one run, 16 questions written by the person who wrote the tools, and no held-out set yet. The result says the agent handles counting and multi-step questions that RAG structurally cannot. It does not prove 100% accuracy. It costs about 3× the LLM calls and 4× the latency, so the Ask page keeps RAG as the default. Details: [`results/agent_metrics.md`](results/agent_metrics.md). Re-score offline with `--rescore`; CI does.

### Queue-mode scaling (simulated LLM latency)

[`scripts/scaling_benchmark.py`](scripts/scaling_benchmark.py) puts 16 catalogues (14 rows each) on one queue and drains it with 1-8 workers through the real submit → SQS → worker → pipeline path. AWS is moto and each LLM call is a **simulated** 0.2 s wait.

| Workers | 1 | 2 | 4 | 8 |
|---|---|---|---|---|
| Wall time | 14.11 s | 6.95 s | 4.28 s | 2.6 s |
| Speedup | 1.0× | 2.03× | 3.3× | **5.43×** |

Work splits evenly (2 jobs each at 8 workers). Scaling is sub-linear: the ideal time at 8 workers is 1.6 s (2 jobs × 4 row batches × 0.2 s), and the rest is per-job overhead (emulated S3/SQS calls, pipeline setup) that the threads share under the Python GIL. **This does not model the Gemini quota:** on the free tier, the API request limit caps real throughput well before 8 workers. Full output: [`results/scaling.md`](results/scaling.md).

### What the SQL analytics found in the evaluated catalogue

[`scripts/analytics_report.py`](scripts/analytics_report.py) runs every query over the 25 products of the frozen extraction run → [`results/analytics_report.md`](results/analytics_report.md). Three findings that point to next steps:
- **Model confidence is a weak quality signal:** 24 of 25 products scored ≥ 0.9, yet 5 of those 24 still needed review. Routing uses validation rules, not confidence.
- **Labels and brands needed a controlled vocabulary:** `Max pressure` / `Maximum Pressure` and `BlueRidge` / `BlueRidge Pumps` counted as different values. Section 15 now fixes this. Labels merge automatically (4 label pairs in this catalogue). The BlueRidge case is suggested to a reviewer, because both rows share the manufacturer "BlueRidge Pumps".
- **Most common problems:** a missing manufacturer name or part number (2 each), and units the normalizer could not read (`56C frame`, `200  C`).

---

# Roadmap

### Done

- [x] Persistence, non-blocking async pipeline, honest UI, retired-model fallback
- [x] Unit normalization, review workflow, live dashboard, export, Docker, CI, deploy config
- [x] Evaluation on hand-labelled data (incl. a held-out catalogue) → `results/metrics.json`; real Evaluation page
- [x] "Ask your catalogue": hybrid RAG + LangGraph workflow with citation checks, evaluated on dev and held-out questions
- [x] JWT sign-in with roles, reviewer audit trail, per-IP rate limits
- [x] Tool-calling catalogue agent (Gemini function calling + LangGraph), evaluated against RAG
- [x] Event-driven ingestion: S3 → SQS → workers with DLQ, Terraform, scaling benchmark (tested on moto)
- [x] PostgreSQL analytics: SQLAlchemy schema, Alembic migrations, idempotent sync, tested SQL reports
- [x] Controlled vocabulary: automatic label standardization, reviewer-approved brand aliases
- [x] Provider fallback (Gemini → Groq → no-LLM answer) and self-reconnecting UI
- [ ] Value vocabularies (e.g. `SS` / `St. Steel` → `Stainless Steel`); several rows per LLM call for large catalogues

### Next

- [ ] Unit conversion between equivalent units (e.g. `1 cm` → `10 mm`)
- [ ] Metabase dashboard on the analytics tables
- [ ] Airflow DAG orchestration
- [ ] PDF catalogue ingestion; ERP / PIM integrations

### Long-term Vision

NEXORA aims to become an AI-native product intelligence layer for industrial commerce, helping organizations transform fragmented supplier information into standardized, trusted, machine-readable product data.

Further reading: [architecture](docs/ARCHITECTURE.md) · [design decisions](docs/DECISIONS.md) · [deployment](docs/DEPLOY.md) · [interview prep](docs/INTERVIEW_PREP.md) · [resume bullets](RESUME_BULLETS.md)

---

# Why NEXORA

Industrial commerce does not only have a search problem. It has a **product understanding problem**.

Before a product can be reliably searched, compared, recommended, quoted, or purchased, its underlying information needs to be structured and trustworthy.

```text
Messy Supplier Data → NEXORA → Structured Product Intelligence → Commerce-Ready Data
```

**NEXORA turns product data chaos into commerce-ready intelligence.**

---

Source code: https://github.com/shanvii18/NexoraAI · Frontend scaffolded with [Lovable](https://lovable.dev); changes pushed to `main` sync back to the Lovable editor.
