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

### D18. Evaluation against hand-labelled gold data, with a held-out set
- **What:** `eval/run_eval.py` runs the real pipeline (real Gemini, no database) over two labelled catalogues and writes `results/metrics.json`. One catalogue is the demo sample (development); the other was written afterwards with different headers and free-text specs (held-out).
- **Why:** Accuracy claims need a ground truth. A held-out set shows whether the pipeline generalises beyond the data it was built against.
- **Trade-off:** 27 labelled rows is small, so a single error moves a metric by several points. Labels were written by one person, so there is no inter-annotator agreement.

### D19. Freeze only the model's output; re-apply rules when scoring
- **What:** The evaluator saves Gemini's raw output per row. At scoring time it runs the same `normalize_product` → `validate_product` calls as the pipeline. Attribute values are scored twice: as the model wrote them (*AI only*) and after the rules (*AI + rules*). Status is scored for the full system only.
- **Why:** `--rescore` then tests the current rules against fixed model output, with no API cost and no LLM randomness. An "AI only" status would just measure our own unit check failing on `lbs`, so it is not reported.
- **Trade-off:** The pipeline gains an optional `on_product` hook (unused by the API).

### D20. Attribute matching by canonical key, numbers compared as numbers
- **What:** Predicted labels map to keys (voltage, power, ...) by keyword, falling back to the unit. Values match when the numbers and canonical unit are equal (`1.50 in` = `1.5 in`). Unlabelled extras such as material are reported but not scored.
- **Why:** The model names attributes freely ("Rated Voltage", "Motor Output"). Strict string matching would measure wording, not correctness.
- **Trade-off:** A label the keyword table doesn't know falls back to its unit, and a very unusual label may be scored under the wrong key. `eval/test_scoring.py` pins the rules down.

### D21. CI proves metrics.json is reproducible
- **What:** CI re-scores the saved predictions (`--rescore`, no API calls) and fails if `results/metrics.json` changes.
- **Why:** No hand-edited numbers: every metric in the README traces back to saved model output and the scoring code.
- **Trade-off:** Changing the scoring rules means re-running `--rescore` and committing the new results.

### D22. Secret-free database diagnostics
- **What:** On a failed ping, `/health/db` and `/api/config` return an issue code (`auth_failed`, `unreachable`, `invalid_uri`, `not_configured`) and a fix hint. The redacted driver error goes to the server log only. A malformed URI no longer crashes startup.
- **Why:** "Disconnected" alone gave no way to tell a wrong password from a missing Atlas IP rule.
- **Trade-off:** Classification uses exception types and message text, so an unfamiliar driver message shows as `unknown`.

### D23. Fixes found by the evaluation
- **What:** (1) Gemini puts weight and length in the schema's `physical_specifications` block, whose units were never normalized (`lbs` and `lb` both reached the output); they are now canonicalized and checked. (2) Temperature and flow had no expected units, so a garbled `°C` returned by the model passed as VALID; it now raises a WARNING.
- **Why:** Both were visible only when real model output was scored against labels. Unit tests built from my own assumptions had missed them.
- **Trade-off:** None; both changes are covered by `validate_features.py`.

### D24. Identity provenance rule: the model may not fill a blank identity field
- **What:** Before validation, any manufacturer, brand or part number that the model returned while the supplier's mapped column (EXACT/ALIAS) is blank is cleared. It is kept only as a warning ("AI suggestion '...' needs confirmation"), and the row becomes NEEDS_REVIEW.
- **Why:** Evaluation run 2 showed the model copying the brand into a blank manufacturer field, which let a row that needed review pass as VALID. Identity values are facts about the supplier's product and must come from the supplier.
- **Trade-off:** A correct guess is also removed and needs one click to confirm in the Review Queue. Columns with an uncertain mapping (AMBIGUOUS/UNMAPPED) are not trusted to say "blank", so the rule does not fire there.

### D25. Keep the free API awake, and say so when it is waking
- **What:** A scheduled GitHub Actions job pings `/health` every 10 minutes. The frontend health check now retries for up to 150 s (30 s per attempt) instead of one 75 s request, and a banner explains the wait after 2.5 s.
- **Why:** Render's free plan sleeps after 15 idle minutes. After a pause, the products page waited 2+ minutes behind a silent spinner, and a cold start longer than 75 s made the site fall back to sample data. The enrichment itself took 26 s for 14 rows; the cold start was the delay.
- **Trade-off:** Scheduled runs can be delayed by GitHub at busy times, so an occasional cold start is still possible (the banner covers it). It uses ~744 of Render's 750 free instance-hours a month, so a second always-on free service would not fit. A paid instance would remove cold starts entirely but breaks the zero-cost rule.

### D26. "Ask your catalogue": hybrid retrieval (BM25 + embeddings, fused with RRF)
- **What:** Questions are answered from stored products. Retrieval runs BM25 keyword search (written in ~40 lines of Python) and cosine similarity over `gemini-embedding-001` vectors (768 dims, free tier), then merges the two rankings with reciprocal rank fusion (k = 60).
- **Why:** BM25 is exact on part numbers and brands ("KV-BV-200", "Kestrel") but cannot connect "heat water" to "immersion heater"; embeddings do the opposite. RRF combines rankings without calibrating two different score scales.
- **Trade-off:** Vectors are cached in MongoDB (keyed by a hash of the product text, so edited products are re-embedded) and searched brute-force in NumPy. That is milliseconds for thousands of products; much larger catalogues would move to Atlas Vector Search (also free on M0). Without a Gemini key, or if embedding fails, search degrades to keyword-only and the response says so.

### D27. Numeric constraints are checked by code, not by the LLM
- **What:** A regex planner reads constraints such as "under 30 kg", "above 1 kW" or "115 V or less", converts units to one base unit per dimension (lb to kg, hp to kW, bar to psi, °F to °C) and filters products before ranking. A product with no value for the filtered dimension is excluded.
- **Why:** Text similarity cannot tell that 38 lb (17.2 kg) is under 30 kg, and LLMs comparing numbers across a long context make mistakes. Code is exact, free and testable. When nothing passes the filters, the graph answers "no product matches" without calling the LLM at all.
- **Trade-off:** Only phrasings the regex knows become filters; others fall back to plain retrieval. Lengths are deliberately not filtered ("1/2 in" can be a pipe size, a diameter or a length).

### D28. LangGraph workflow with a citation guard (not a free-roaming agent)
- **What:** `plan → retrieve → answer → check` as a LangGraph `StateGraph`, with conditional edges: no match → answer without the LLM; ungrounded answer → retry once with feedback. Retrieval is a LangChain `BaseRetriever`. The check node deletes any cited product id that retrieval did not return and flags answers that claim a result but cite nothing.
- **Why:** The LLM is the only step that can invent facts, so its output is verified against what retrieval actually returned. A fixed graph with explicit branches is predictable, testable offline (`tests/validate_rag.py` uses scripted fakes) and cheap: at most two LLM calls per question. An open tool-calling agent would make more calls and be harder to evaluate for no gain on this task.
- **Trade-off:** The graph cannot decide to use tools it was not given (e.g. a price lookup). LangGraph/LangChain add ~34 MB of memory and are imported on the first question, so API cold starts are unaffected.

### D29. LangSmith tracing is optional; fine-tuning is deliberately not done
- **What:** Setting `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` (free Developer plan) sends every graph run, retriever call and Gemini answer to LangSmith. Without them nothing leaves the server. No model is fine-tuned.
- **Why:** Tracing is the standard way to debug multi-step LLM flows, but a public demo must not depend on a third-party account. Fine-tuning would need a GPU (not available, and paid options break the zero-cost rule) and far more labelled data than the 29 rows and 25 questions in `eval/`; the measured errors are fixed more cheaply by rules (D23, D24, D27) and retrieval.
- **Trade-off:** If evaluation one day shows a systematic error that prompting and rules cannot fix, a parameter-efficient fine-tune (LoRA) on a free Colab GPU would be the next step, measured with the same eval sets.

### D30. Superlatives: the LLM classifies, code compares
- **What:** "lightest", "heaviest", "highest pressure" etc. become a sort key. Retrieval takes the most relevant products, sorts them by the value in base units, and the model is asked only which of them are the kind of product asked about. The check node then picks the first of those and writes the answer sentence itself.
- **Why:** RAG evaluation runs 1-3 and held-out run 1: the model picked 11.5 kg over 19 lb (8.6 kg) as the lightest motor even with "≈ 8.62 kg" written next to it, and "46 lb" over "31 kg" as the heaviest pump even when the list was already sorted and it was told to take the first one. Classification (is this a motor?) is what LLMs are good at; arithmetic across units is not.
- **Trade-off:** If more than `top_k` products of the asked kind exist, the extreme one can fall outside the relevance window. The answer sentence for superlatives is a template, less fluent than model text. Run 3 also showed the order matters: sorting a wide pool first pushed every motor out of the results.

### D31. One HTTP attempt per Gemini call, with a timeout
- **What:** The Gemini client is created with `HttpOptions(timeout=60 s, retry_options=attempts=1)`. Retries and model fallback stay in our own code.
- **Why:** `gemini_request_timeout_s` was defined but never passed to the client, and the SDK retried 503 "high demand" responses internally: one RAG answer took 248 s before our fallback ever ran. This also affected enrichment latency.
- **Trade-off:** A slow but valid response over 60 s is cut off and retried on the next model. Extraction calls in the evaluations finish well under that.

### D32. JWT bearer tokens with three roles (self sign-up added later, see D43)
- **What:** `POST /api/auth/login` returns a signed JWT (HS256, 60 min) carrying email and role. Roles are viewer < reviewer < admin. With `AUTH_ENABLED=true`, running enrichment, single-row extraction and approving/rejecting need a reviewer; managing users needs an admin. Reading and asking stay public. Accounts come from an admin or from environment variables (admin, plus an optional public demo reviewer).
- **Why:** Enrichment spends AI quota and reviews change data, so they need an identity; the review record now stores `reviewed_by`, which turns the audit trail from "approved at 10:42" into "approved by whom". Stateless tokens need no session store, which suits one free instance. Open sign-up would let anyone spend the quota.
- **Trade-off:** A token cannot be revoked before it expires (60 minutes); a deny-list would need shared state. Auth is off by default so local development and tests need no setup, and `check_secret()` refuses to start with auth on and a JWT secret shorter than 32 characters.

### D33. scrypt from the standard library for passwords
- **What:** `hashlib.scrypt` (n=2^14, r=8, p=1, 16-byte random salt), stored with its parameters; verification with `hmac.compare_digest`. Unknown emails still run one hash so response time does not reveal which accounts exist, and both cases return the same message.
- **Why:** scrypt is memory-hard and on OWASP's recommended list; using the standard library avoids an extra dependency and its native build on Windows.
- **Trade-off:** Argon2id is OWASP's first choice; switching later is possible because the scheme name is stored with every hash.

### D34. In-memory sliding-window rate limits per client IP
- **What:** `/api/ask`, single-row extraction, enrichment runs and login are limited per IP (configurable; login is on by default at 10/min, the rest are set in `render.yaml`). A 429 carries `Retry-After`. Behind Render's proxy the client IP is the last `X-Forwarded-For` entry, because earlier entries can be forged by the caller.
- **Why:** The public demo runs on a free Gemini quota that a single script could drain in minutes.
- **Trade-off:** Counters live in process memory: they reset on restart and are not shared across replicas. One free instance makes that acceptable; several instances would need Redis.

### D35. A tool-calling agent next to RAG, not instead of it
- **What:** `POST /api/agent` runs a LangGraph loop (model → tools → model … → `final_answer`) with Gemini function calling. Five tools are plain Python over the stored products: `search_catalogue` (the RAG retriever, filters included), `get_product`, `count_products` (optionally grouped), `list_products` (exact filters, including missing fields) and `compare_products` (unit-converted, sorted). The model finishes by calling `final_answer`, which gives a structured answer (text, product ids, count, found).
- **Why:** RAG can only answer from the top-k retrieved products, so "how many need review?", "which brand has the most?" or "what is the status of the lightest pump?" are out of its reach. The agent picks the steps; code does the counting and comparing, which the RAG evaluation showed the model gets wrong.
- **Safety rails:** at most 8 model calls per question; a plain-text reply gets one nudge to call `final_answer`; product ids in the answer must have appeared in a tool result during the run, otherwise they are removed and reported; unknown tools or bad arguments become error results the model can recover from, never exceptions.
- **Trade-off:** more model calls per question (measured: 54 calls for 16 questions vs 16 for RAG; median 6.1 s vs 1.4 s), so slower and more quota per question. The Ask page therefore keeps "Quick answer (RAG)" as the default and offers the agent as a second mode. Evaluated against RAG on the same questions (`eval/agent/`).

### D36. Queue mode: S3 → SQS → workers, beside the in-process pipeline
- **What:** `POST /api/jobs` uploads the catalogue to S3, records a job and sends an SQS message; `python -m app.worker` processes messages with the existing pipeline. A message is deleted only after success; failures are redelivered and land in a dead-letter queue after 3 deliveries; a duplicate delivery of a finished job is skipped. All AWS calls go through boto3 with the endpoint from `AWS_ENDPOINT_URL`.
- **Why:** the in-process background task dies with the API process and cannot spread work across machines. A queue gives retries, a DLQ for poison files and horizontal scaling by adding workers.
- **Testing:** moto (in-process AWS emulator) in CI and in `validate_cloud.py`; LocalStack is supported through `AWS_ENDPOINT_URL` but has not been run yet (no Docker on the development machine). No AWS account is used and nothing is deployed to AWS.
- **Trade-off:** more moving parts (bucket, queue, worker process) and at-least-once delivery, which forces idempotent processing. It stays off by default; the free Render demo keeps the simpler in-process path.

### D37. Terraform for the queue infrastructure, validated in CI only
- **What:** `infra/terraform` defines the bucket (public access blocked, SSE, uploads expire after 30 days), queue (long polling, 15 min visibility timeout), DLQ redrive and an IAM policy limited to the five S3/SQS actions the code uses. It targets LocalStack by default (`use_localstack = true`).
- **Why:** reviewable, repeatable infrastructure instead of console clicks; least privilege is visible in code.
- **Trade-off:** CI runs `fmt -check` and `validate` but never `apply` (no account, zero cost), so provider-side errors such as name collisions would only show on a real apply.

### D38. Scaling measured with simulated LLM latency, quota not modelled
- **What:** `scripts/scaling_benchmark.py` drains 16 catalogues with 1/2/4/8 thread workers through the real queue code on moto; result 5.43× at 8 workers.
- **Why:** shows the queue spreads work evenly and how much per-job overhead limits speedup, for free and repeatably.
- **Trade-off:** it is not an end-to-end production number: the Gemini free-tier quota would cap real throughput long before 8 workers, and moto has no network latency. Both caveats are written into `results/scaling.json`.

### D39. PostgreSQL as an analytics copy, MongoDB stays the source of truth
- **What:** SQLAlchemy Core tables (`products`, `product_attributes`, `product_issues`), an Alembic migration, an idempotent sync from MongoDB, and reporting queries in `sql/analytics.sql`.
- **Why:** the nested product document suits MongoDB and the LLM schema, but questions like "fill rate per attribute" or "issues per brand" are natural joins and GROUP BYs. A flat SQL copy also plugs into BI tools (Metabase) without touching the app.
- **Testing:** `validate_analytics.py` checks the migration against the schema (Alembic `compare_metadata`), sync idempotency and the exact answer of every query. It runs on SQLite locally and on a PostgreSQL 16 service in CI.
- **Trade-off:** two stores can disagree between syncs (eventual consistency). The SQL side is read-only and rebuilt from Mongo, so a bad sync is fixed by re-running it. Queries stick to portable SQL (no `FILTER`, `ROUND` on `NUMERIC`), giving up some PostgreSQL-only features.

### D40. Controlled vocabulary: labels automatic, brands only with approval
- **What:** `app/services/vocabulary.py` standardizes attribute labels (abbreviations + a synonym table) and suggests brand merges. Approved brand aliases live in a Mongo `vocabulary` collection, are applied in the pipeline after validation, and update already stored products. Every brand change adds a warning to the product. The SQL copy gains `product_attributes.canonical_label` (Alembic migration 0002).
- **Why:** the analytics showed the same attribute and brand split under different spellings, so fill rates and per-brand counts were wrong.
- **Why labels are not overwritten on the product:** the label is evidence of what the supplier or model wrote. The `Product` schema is also sent to Gemini, so a new field would change what the model is asked to fill. And the frozen RAG evaluation caches are keyed by product text. So the standardized label is derived where it is used (SQL, suggestions).
- **Why brands need approval:** a brand is identity data, and a wrong merge silently corrupts records. Suggestions need evidence (same manufacturer, one name extends the other, or a case/punctuation/legal-suffix variant). A shared first word across different manufacturers is not suggested.
- **Trade-off:** synonyms are a hand-maintained list (conservative: `Pressure Rating` is not assumed to mean `Maximum Pressure`), and someone has to review the suggestions.

### D41. Catalogue size: measure our code separately from the LLM
- **What:** `scripts/benchmark.py --rows 10000 --latency-ms 0` measures the pipeline without the LLM: 10,000 rows in 9.1 s. The README states the LLM-bound throughput separately, from measured call latency.
- **Why:** "how big a catalogue" has two answers. The code handles thousands of rows per second; the LLM step (one call per row, free-tier quota) limits real throughput to roughly 0.5 rows/s. Mixing them would overstate capacity.
- **Trade-off:** the 10,000-row number excludes MongoDB writes and the LLM; it is the code's ceiling, not an end-to-end figure.

### D42. Groq as a backup LLM, and no dead ends for the user
- **What:** extraction and RAG answers fall back from Gemini to Groq (free tier, OpenAI-compatible API, called with httpx, so no new SDK), then to a no-LLM extractive answer. The agent falls back to RAG; a failing query embedding falls back to keyword search. The UI retries the API quietly every 20 s and turns network, 429 and 5xx errors into plain messages.
- **Why:** the free Gemini quota ran out after roughly 55 calls in one day during development, and the free API server sleeps. Users should get an answer or a clear "try again", never a stack trace or "start the backend".
- **Safety:** Groq has no response-schema feature, so the JSON Schema goes in the prompt (JSON mode) and the reply is validated by the same Pydantic model. Invalid output moves to the next model and is never patched up. If every provider fails, the row fails; nothing is invented.
- **Trade-off:** a second provider means a second model's quirks. The evaluation numbers in `results/` are Gemini's; Groq-extracted rows are not evaluated separately yet. When Groq is configured, Gemini gets one attempt per model, so a short Gemini hiccup goes to Groq instead of being retried.
- **Update (model ids):** the first live check returned 404 for both default Groq model ids (Groq retires models). Rather than hard-coding new names, when every configured model returns 404, `groq_json` asks Groq's `/models` for the live list and tries up to 3 chat models, preferring larger ones (speech, guard and inactive models are skipped). Outages (5xx) do not trigger discovery. `GROQ_MODELS` still overrides.

### D43. Self sign-up, after all
- **What:** the login page has "I have an account" / "I'm new here". `POST /api/auth/signup` creates an account and signs straight in. The role comes from the server (`SIGNUP_ROLE`, default reviewer; admin is never handed out), and the client cannot choose it. Sign-up only inserts: an existing email gets 409 and its password is never touched, so sign-up cannot be used to take over an account. It is limited to 5 per IP per hour and can be switched off with `ALLOW_SIGNUP=false`. The password field has a show/hide button, and every page's header has Sign in / Sign up, or the account menu once signed in.
- **Why:** D32 ruled out open sign-up to protect the AI quota, but the hosted demo already shows a public reviewer login, so sign-up opens nothing new there. Users expect to create their own account, and a separate identity per person makes the review audit trail (`reviewed_by`) meaningful.
- **Trade-off:** there is no email verification or password reset by email (no free mail service is set up), so an address is not proven to belong to whoever registered it. The quota itself is still protected by the per-IP rate limits on enrichment and asking. For a real deployment, set `SIGNUP_ROLE=viewer` and promote people through the admin API.

### D44. Password reset by emailed one-time link (Gmail SMTP)
- **What:** "Forgot password?" on the sign-in form opens `/reset-password`. `POST /api/auth/forgot-password` stores the SHA-256 of a random 32-byte token with a 30-minute expiry and emails the link over SMTP (`smtplib`, standard library; Gmail with an app password by default). `POST /api/auth/reset-password` sets the new password, deletes the token so the link works once, and signs in.
- **Safety:** the answer is the same 202 whether or not the email has an account, and the email is sent after the response, so neither the message nor the timing reveals which emails are registered. Only the token hash is stored, so a database leak gives no working links. The link's host is `FRONTEND_URL` or the caller's Origin only if it is a configured CORS origin, so an attacker cannot make the email point at their own site. 5 requests per IP per hour.
- **Why Gmail SMTP:** free (about 500 emails a day), needs no domain, and needs no new dependency. Resend and Brevo have free tiers too, but they need a verified domain or an extra account.
- **Trade-off:** tokens issued before a reset stay valid until they expire (60 minutes), because JWTs are stateless (see D32). The admin and demo accounts are re-created from environment variables on every restart, so their passwords are managed on Render, not by this flow.

### D45. Instant first load: show a saved copy while the free API wakes
- **What:** the site ships `public/snapshot.json`, a read-only copy of the live catalogue and dashboard stats made by `scripts/make_snapshot.py`. Vercel serves it from its CDN in well under a second. Until the API answers, the products, product detail and dashboard pages show the newest saved copy: the last live data this browser saw (localStorage), or else the snapshot. A banner says a saved copy is on screen, and live data replaces it on its own once the API is up. Sample data is now only for builds with no backend at all.
- **Why:** Render's free plan sleeps after 15 idle minutes, and waking takes 20-60 s (measured; the app itself imports in ~2.6 s, so the rest is the platform). First-time visitors from a LinkedIn or Reddit post would otherwise stare at a spinner. Keeping the API awake around the clock needs an external pinger and uses most of the 750 free instance-hours a month, which are shared by every free service in the Render workspace.
- **Trade-off:** the saved copy can be out of date until the API answers; re-run the script after the catalogue changes. Actions (sign in, upload, review, ask) still need the live API and wait for it. localStorage is read through `useSyncExternalStore` so server rendering and hydration agree.
