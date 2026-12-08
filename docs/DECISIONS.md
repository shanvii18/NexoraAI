# Design decisions

Each entry: **what** we chose, **why**, and the **trade-off**. Newest phase at the bottom.

---

## Phase 0 — Cleanup and critical fixes

### D1. `run_pipeline` is `async`; the Gemini call runs in `asyncio.to_thread`
- **What:** The pipeline function is awaited directly by the FastAPI route. Each row's blocking extractor runs in a worker thread.
- **Why:** The old code started a second event loop inside an async route, which raises `RuntimeError`. So MongoDB saves silently never happened, and the server froze while a catalogue was processing.
- **Trade-off:** About 0.7 ms of thread overhead per row (zero-latency benchmark: 1,172 → 652 records/s). That is negligible next to an LLM call of hundreds of ms. Rows are still processed one at a time; Phase 4 adds concurrency.

### D2. `StoredProduct(Product)` carries `product_id`, not `Product` itself
- **What:** A subclass adds `product_id` only for records that were saved.
- **Why:** `Product` is also the JSON schema sent to Gemini. Putting `product_id` there would invite the model to invent database IDs. Setting an unknown attribute on a Pydantic model also raises `ValueError`, which was the second persistence bug.
- **Trade-off:** One extra model class, but the AI contract and the storage contract stay separate.

### D3. Check MongoDB once per run, not once per row
- **What:** Ping the database before the loop. If it is down, skip persistence for the run and return a short `persistence_error`.
- **Why:** Otherwise every row would wait for the 5 s server-selection timeout (a 100-row file = 8+ minutes of waiting).
- **Trade-off:** If the database comes back mid-run, that run still won't save. The user re-runs.

### D4. Upload limit lowered from 250 MB to 25 MB
- **What:** `MAX_UPLOAD_SIZE_BYTES` defaults to 25 MB (configurable).
- **Why:** Files are parsed in memory with Pandas, and free hosting tiers have about 512 MB of RAM. 250 MB uploads could crash the server.
- **Trade-off:** Very large catalogues must be split, or go through the event-driven S3 path planned for Phase 8.

### D5. No `localhost` fallback in production builds
- **What:** The frontend uses `VITE_API_BASE`. Only `npm run dev` falls back to `127.0.0.1:8010` (8010, not 8000, so it does not clash with other local projects).
- **Why:** The live site was calling `127.0.0.1:8000`, which on a visitor's machine is their own laptop, so uploads always failed.
- **Trade-off:** Without a hosted backend, the live Ingestion page shows "Backend not connected" instead of a working upload. That is honest until Phase 1 deploys the API.

### D6. Mock pages carry a visible "Sample data" badge
- **What:** Dashboard, Products, Product detail, Review, Evaluation and Export show a badge. Fake claims ("34 catalogues connected", "12,480 records commerce-ready") were removed.
- **Why:** Hard-coded numbers presented as real are the fastest way to lose an interviewer's trust.
- **Trade-off:** The demo looks slightly less "finished" until Phase 10 wires those pages to real data.

### D7. `.gitattributes` with `eol=lf`
- **What:** Force LF line endings in the repo and working tree.
- **Why:** On Windows with `core.autocrlf=true`, Prettier reported 7,931 `Delete ␍` lint errors.
- **Trade-off:** None in practice. Windows editors handle LF fine.

---

## Phase 0.1 — Hotfixes found while testing for real

### D8. Default model `gemini-3.5-flash-lite` + fallback chain
- **What:** Try models in order. 404 (retired) skips to the next model at once; 429/503 retry with exponential backoff; 401/403 fail fast.
- **Why:** `gemini-2.0-flash` was retired by Google, so every extraction failed with 404. Busy models also return 503 at peak times.
- **Trade-off:** Different models can extract slightly differently. The model used is configurable (`GEMINI_MODEL`, `GEMINI_FALLBACK_MODELS`).

### D9. Bounded concurrency with `asyncio.Semaphore`
- **What:** Up to `PIPELINE_CONCURRENCY` (default 4) rows are extracted at once, and results keep source-row order (`asyncio.gather`).
- **Why:** LLM calls are slow and I/O-bound. Benchmark: 4.80 → 18.53 rows/s with 200 ms simulated latency.
- **Trade-off:** More parallel calls hit free-tier rate limits sooner. Kept low on purpose; 429s are retried.

### D10. Backend on port 8010, and the health check verifies identity
- **What:** Dev API on 8010. The frontend only trusts `/health` if it returns `service: "nexora-backend"`.
- **Why:** Another local project held port 8000, so uploads went to the wrong app (HTTP 413).
- **Trade-off:** None.

## Phase 1 — Usable product

### D11. Rules normalize units, not the LLM
- **What:** A deterministic normalizer turns raw text into value + canonical unit, and checks the unit against the attribute (Voltage must be V).
- **Why:** Units must be exact and repeatable. Rules are free, fast, testable (18 table-driven cases) and never invent values. Unknown text is kept and flagged.
- **Trade-off:** New units need a code change (`UNIT_ALIASES`). We do not convert between unit systems.

### D12. Skip exact duplicate rows before extraction
- **What:** `DataFrame.duplicated()` rows are reported as `skipped`.
- **Why:** A duplicate costs an LLM call and creates a second copy of the same product.
- **Trade-off:** Near-duplicates (different spacing or case) are still processed. That needs fuzzy matching later.

### D13. Store the raw supplier row with each product
- **What:** `StoredProduct.raw_source` keeps the row exactly as uploaded.
- **Why:** It powers the Before → After view and the evidence panel, and makes every value traceable.
- **Trade-off:** Roughly doubles document size. Fine at this scale.

### D14. Review = product-level decision with an audit record
- **What:** `POST /api/products/{id}/review` sets VALID/INVALID, applies optional identity corrections, and stores `previous_status`, the corrections, a note and a timestamp.
- **Why:** Human-in-the-loop decisions must be explainable later ("who changed this and why").
- **Trade-off:** No user accounts yet, so the audit record has no reviewer identity.

### D15. Extractor injected as a FastAPI dependency
- **What:** `Depends(get_row_extractor)`. Tests use `app.dependency_overrides` to run the API offline.
- **Why:** Tests stay free and deterministic without monkey-patching.
- **Trade-off:** None.

### D16. Remove UI that pretended to work
- **What:** Removed fake notifications, the fake user menu and API keys, a settings form that saved nothing, export "destinations" naming real companies, and dead pagination. Replaced them with real data or a read-only `/api/config` view.
- **Why:** A demo that is honest about what it does is more convincing than one that looks bigger than it is. It also removed a personal email from the public site.
- **Trade-off:** Fewer surface features until they are actually built.

### D17. Public-demo guards
- **What:** `MAX_ROWS_PER_RUN` (Render: 50) and a 25 MB upload limit.
- **Why:** Each row is one LLM call on a free quota, and a public link can be used by anyone.
- **Trade-off:** Large catalogues must be split.
