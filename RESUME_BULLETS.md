# Resume bullets for NEXORA

Every number below is reproducible from a script in this repo (source in brackets). Pick 3-4 bullets. Keep the wording honest: say "tested on moto (LocalStack-compatible)", never "deployed on AWS"; this project does **not** fine-tune a model.

**NEXORA: AI product-data enrichment platform** · Python, FastAPI, Gemini, LangGraph, MongoDB, PostgreSQL, React/TypeScript, Docker, AWS (S3/SQS), Terraform, GitHub Actions

- Built an LLM extraction pipeline (Gemini + Pydantic schemas) with a deterministic validation layer that raised attribute F1 from 74% to 97% on hand-labelled supplier data and routed 100% of incomplete records to human review. *(results/metrics.json)*
- Designed a hybrid RAG system (BM25 + Gemini embeddings, reciprocal rank fusion, unit-aware numeric filters) as a LangGraph workflow with citation checks; 90% of answers cited exactly the right products on held-out questions; Recall@5 rose from 92.7% (keyword-only baseline) to 100%. *(results/rag_heldout_metrics.json)*
- Built a tool-calling agent (Gemini function calling, LangGraph, 6 typed tools, step limit, grounding check) that answered 16/16 multi-step catalogue questions vs 5/16 for RAG. *(results/agent_metrics.json)*
- Built an event-driven ingestion path (S3 → SQS → workers, dead-letter queue, idempotent processing) with Terraform IaC. Measured a 5.4× throughput gain from 1 to 8 workers with simulated LLM latency (tested on the moto AWS emulator). *(results/scaling.json)*
- Made enrichment 3.9× faster (4.8 → 18.5 rows/s, simulated LLM latency) with bounded async concurrency. Capped each LLM call at 60 s (one call had taken 248 s because of hidden SDK retries), with a model fallback chain. *(results/benchmark_*.json)*
- Secured the API with JWT auth, scrypt password hashing, role-based access and per-IP rate limiting. Added a PostgreSQL analytics layer (SQLAlchemy, Alembic, tested SQL reports) beside MongoDB.
- Set up CI that re-scores frozen LLM outputs on every push, so published metrics can't drift silently. CI also runs tests against MongoDB and PostgreSQL service containers, builds and smoke-tests the Docker image, and validates the Terraform.

## Short version (one line)

> NEXORA: LLM product-data pipeline (Gemini, FastAPI, LangGraph) with rule-based validation (F1 74% → 97%), hybrid RAG (90% exact citations, held-out), a tool-calling agent, and S3/SQS workers with Terraform (5.4× scaling, tested on the moto AWS emulator).

## Keywords covered (for ATS)

Python · FastAPI · Pydantic · asyncio · LLM · Gemini · RAG · embeddings · hybrid search · BM25 · LangChain · LangGraph · LangSmith · agentic AI · function calling · prompt engineering · evaluation · MongoDB · PostgreSQL · SQLAlchemy · Alembic · SQL · AWS S3 · AWS SQS · boto3 · Terraform · LocalStack · Docker · Docker Compose · CI/CD · GitHub Actions · JWT · RBAC · rate limiting · React · TypeScript · TanStack · Tailwind

**Do not claim:** fine-tuning, an AWS production deployment, or user/traffic numbers. None of these exist.
