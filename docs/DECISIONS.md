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
