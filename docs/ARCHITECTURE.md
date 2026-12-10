# NEXORA architecture

This document walks through how a supplier catalogue becomes trusted product data, and how the optional parts (RAG, agent, queue mode, SQL analytics) attach to that core. The reasons behind each choice are in [DECISIONS.md](DECISIONS.md). Measured numbers are in the [README results](../README.md#results).

## 1. Big picture

```mermaid
flowchart TB
    subgraph Client
        UI["React 19 + TanStack Router/Query<br/>(Vercel)"]
    end
    subgraph API["FastAPI (Docker on Render)"]
        AUTH["JWT auth + roles<br/>per-IP rate limits"]
        PIPE["Enrichment pipeline"]
        ASK["/api/ask: RAG workflow"]
        AGENT["/api/agent: tool-calling agent"]
        JOBS["/api/jobs: queue mode"]
    end
    UI --> AUTH --> PIPE & ASK & AGENT & JOBS
    PIPE --> MONGO[("MongoDB<br/>products, pipeline_runs,<br/>users, embeddings, jobs")]
    ASK --> MONGO
    AGENT --> MONGO
    PIPE & ASK & AGENT --> GEMINI["Gemini API<br/>model chain with fallback"]
    JOBS -.-> S3[("S3")] -.-> SQS["SQS → DLQ after 3 tries"] -.-> WORKER["Workers (N)"] -.-> PIPE
    MONGO -.->|"python -m app.analytics.sync"| PG[("PostgreSQL<br/>analytics")]
```

Solid paths are always on. Dashed paths are off by default and need configuration (`QUEUE_ENABLED`, `ANALYTICS_DATABASE_URL`).

## 2. The enrichment pipeline (core)

`app/services/pipeline.py::run_pipeline`. The principle is **AI proposes, rules verify**.

| Step | Module | What happens |
|---|---|---|
| Ingest | `services/ingestion.py` | CSV / XLSX into rows with Pandas; exact duplicates dropped |
| Map columns | `services/column_mapper.py` | Supplier headers mapped to schema fields by rules and aliases, so the LLM gets labelled input |
| Extract | `services/gemini.py` | One Gemini call per row with a **Pydantic response schema**; rows run concurrently under `Semaphore(PIPELINE_CONCURRENCY=4)`; each call has a 60 s timeout and falls back through `gemini-3.5-flash-lite → gemini-flash-lite-latest → gemini-3.5-flash` |
| Provenance | `services/validation.py` (rule added after the evaluation) | Identity values the model filled in for a **blank** supplier column are removed and turned into a warning (the model once copied the brand into a missing manufacturer) |
| Normalize | `services/normalizer.py` | Units to a canonical spelling (`230V → 230 V`, `lbs → lb`) |
| Validate | `services/validation.py` | Missing identity fields → `NEEDS_REVIEW`; unreadable units → `WARNING`; otherwise `VALID`. Review routing uses these rules, **not** model confidence |
| Vocabulary | `services/vocabulary.py` | Reviewer-approved brand aliases are applied (with a warning); labels are standardized where they are reported |
| Persist | `services/repository.py` | `StoredProduct` (product + raw supplier row + review record) in MongoDB |

The run executes as a background task; the UI polls run status. A human review (approve / correct / reject) is stored on the product together with `reviewed_by`.

## 3. Ask your catalogue: RAG (`app/rag`)

A LangGraph workflow: **plan → retrieve → answer → check**.

1. **Plan** (`filters.py`, no LLM). Regexes turn "under 30 kg", "at least 1 kW" and "115 V or less" into numeric filters, with every value converted to a base unit (V, kW, kg, psi, °C, L/min, RPM, dBA). "Lightest" or "highest pressure" becomes a `Ranking`. The constraint phrases are removed from the search text.
2. **Retrieve** (`retrieval.py`, exposed as a LangChain `BaseRetriever`). BM25 (own implementation) and cosine similarity over `gemini-embedding-001` vectors (768-dim, cached in Mongo by text hash) are fused with **reciprocal rank fusion** (k = 60). Filters are applied, then for superlatives the most relevant candidates are sorted by the converted value.
3. **Answer** (`agent.py`). Gemini returns a structured `AnswerDraft` (answer text + cited product ids). For superlatives the LLM only says which candidates are the right kind of product; code picks the extreme and fills an answer template (LLMs mis-compare "19 lb" and "11.5 kg").
4. **Check.** Cited ids not in the retrieved set are removed; if nothing valid is left, the answer is retried once. If no product passes the filters, the workflow returns "not in the catalogue" without an LLM call.

Tracing to LangSmith turns on when `LANGSMITH_TRACING` and `LANGSMITH_API_KEY` are set (`core/tracing.py`).

## 4. Catalogue agent (`app/agent`)

For questions that need counting, grouping or several lookups, which top-k retrieval cannot answer.

- `tools.py` defines six tools with JSON schemas: `search_catalogue` (the RAG searcher), `get_product`, `count_products` (optionally grouped), `list_products` (filters on status, brand, missing fields), `compare_products` (unit-aware), and `final_answer`. Tool errors are returned to the model as results instead of crashing the loop.
- `graph.py` is a LangGraph loop `model ⇄ tools` using Gemini **function calling** (automatic function calling disabled, so the graph controls execution). Raw model `Content` objects are kept in history so Gemini's thought signatures survive between turns.
- **Rails:** at most 8 model calls; a reply without `final_answer` gets one nudge; final cited ids must have appeared in a tool result (grounding check). The UI shows the full tool trace.

## 5. Security (`core/security.py`, `core/rate_limit.py`, `api/deps.py`)

- Passwords: salted **scrypt** (stdlib), compared with `hmac.compare_digest`; unknown emails take the same time as wrong passwords.
- Tokens: **JWT HS256**, 60 min, secret must be ≥ 32 chars (checked at start-up).
- Roles: `viewer < reviewer < admin` via a `require_role` dependency (a no-op when `AUTH_ENABLED=false`, which is the local default).
- Rate limits: sliding window per client IP on everything that spends AI quota and on sign-in; behind Render's proxy the client IP is the last `X-Forwarded-For` entry.

## 6. Queue mode (`app/cloud`, `app/worker.py`, `infra/terraform`)

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant S as S3
    participant Q as SQS
    participant W as Worker
    participant M as MongoDB
    C->>A: POST /api/jobs (file)
    A->>S: put uploads/<job_id>/<file>
    A->>M: job {status: queued}
    A->>Q: send {job_id, s3_key}
    A-->>C: 202 {job_id}
    W->>Q: receive (long poll)
    W->>M: status running, attempts = receive count
    W->>S: get file
    W->>W: run_pipeline
    alt success
        W->>M: status done + summary
        W->>Q: delete message
    else failure
        W->>M: status failed + error
        Note over Q: message reappears after the visibility timeout;<br/>after 3 receives SQS moves it to the DLQ
    end
    C->>A: GET /api/jobs/<job_id>
```

- **At-least-once delivery** is handled by making processing idempotent: a message for a job already `done` is deleted and skipped.
- The upload is written before the message is sent, so a message never points at a missing file.
- One worker keeps one asyncio event loop for its lifetime (the async Mongo client is bound to the loop it was created on).
- boto3 reads the endpoint from `AWS_ENDPOINT_URL`, so the same code targets moto (tests), LocalStack or AWS. Only moto has actually been exercised; it has **not** been deployed to AWS.
- Terraform defines the bucket (public access blocked, SSE, uploads expire after 30 days), queue (long polling, 15 min visibility timeout), DLQ (`maxReceiveCount = 3`) and an IAM policy limited to the five calls the code makes.

## 7. SQL analytics (`app/analytics`, `migrations`, `sql/analytics.sql`)

MongoDB is the source of truth. `python -m app.analytics.sync` flattens products into `products`, `product_attributes` and `product_issues`. Each batch is a delete-then-insert in one transaction, so re-running it is safe. Alembic owns the schema; a test fails if the migration and `schema.py` drift. The reporting queries are portable SQL, checked on PostgreSQL 16 in CI and on SQLite locally.

## 8. Evaluation and CI

- Every LLM-backed feature has a script that calls the real model once, **freezes** the model outputs (`results/*_predictions.json`) and computes metrics from them. `--rescore` recomputes metrics from the frozen outputs with no API calls. CI does this and fails if any committed metric changes, so a code change cannot silently move a published number.
- Held-out sets (a second catalogue for extraction, held-out RAG questions) were committed before further tuning.
- CI jobs: backend checks (MongoDB + PostgreSQL service containers, all `validate_*.py`, reproducibility), frontend (lint, types, build), Docker build + smoke test, Terraform fmt + validate.

## 9. Scaling notes

| Bottleneck | Today | Next step |
|---|---|---|
| Gemini free-tier quota | Model fallback chain, per-IP rate limits | Paid tier or batching several rows per call |
| One API process doing the pipeline | Optional queue mode, workers scale out (5.43× with 8 workers in the simulated benchmark) | Autoscale workers on queue depth |
| Brute-force vector search (NumPy) | Fine for thousands of products | Atlas Vector Search or pgvector beyond that |
| Embedding cost | Cached by text hash in Mongo | — |
| Render free tier sleeps | Wake banner in the UI, keep-warm cron | Paid instance |
