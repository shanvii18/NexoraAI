# NEXORA: interview preparation

Questions an interviewer is likely to ask about this project, with answers grounded in the code and the measured results. Every number here comes from a file in `results/`. If a number changes, re-run the script and update this page.

## The 60-second pitch

> Industrial suppliers send product catalogues as messy spreadsheets: different headers, units written ten ways, specs hidden in free text. NEXORA turns them into a clean, validated product schema. An LLM (Gemini) extracts attributes into a Pydantic schema; deterministic rules then normalize units, check provenance and decide what a human must review. On 27 hand-labelled rows, attribute F1 goes from about 74% for the raw model to about 97% after the rules, and every row that needed a human was sent to review. On top of that I built hybrid RAG and a tool-calling agent to ask questions about the catalogue, JWT auth, an S3/SQS queue mode with Terraform, and a PostgreSQL analytics copy, all tested in CI.

---

## Product and design

**1. Why not let the LLM do everything?**
Because I measured it. The raw model scored about 74% attribute F1; the rules layer (unit normalization, provenance, validation) brings it to about 97%. More importantly, the model once **invented a manufacturer**: it copied the brand into a blank field, so a row that should have gone to review passed as VALID. A deterministic provenance rule now fixes that class of error every time. The LLM is good at reading messy text. Code is better at anything that must always hold.

**2. How do you know your accuracy numbers are real?**
Hand-labelled gold data (27 rows from two catalogues, one held out), a scoring script with its own unit tests, and **frozen predictions**: the model's raw outputs are saved, and `--rescore` recomputes every metric from them with no API calls. CI re-scores and fails if a committed metric changes. I also report the limits: it is a small sample (one error moves a metric 1-4 points), and two runs on the same day differ because LLM output varies.

**3. What would you do with more time?**
Send several rows per LLM call (the LLM is the throughput limit), add value vocabularies (`SS` → `Stainless Steel`), conversion between equivalent units, PDF ingestion, and a larger labelled set.

**3b. Tell me about a feature that came from your own data.**
The SQL analytics showed `Max pressure` vs `Maximum Pressure` and `BlueRidge` vs `BlueRidge Pumps` counted as different things. So I added a controlled vocabulary. Labels are standardized automatically, because that changes no value. Brands are identity data, so the system only suggests a merge when there is evidence (same manufacturer, one name extends the other) and a reviewer approves it. The approval updates stored products with a warning and applies to future runs.

**3c. How big a catalogue can it process?**
Two answers. Our code (parse, map, normalize, validate) did 10,000 rows in 9.1 s. The LLM step is one call per row, 4 at a time, at about 8 s each on the free tier: roughly 0.5 rows/s, so about 35 minutes per 1,000 rows, and the free daily quota runs out first. So: runs capped by `MAX_ROWS_PER_RUN`, queue mode to spread them, and batching rows per call as the next optimization.

## LLM engineering

**4. How do you get reliable structured output from an LLM?**
Gemini's response schema is generated from Pydantic models, so the output parses into typed objects or fails loudly. Database ids, review decisions and source rows live in a separate `StoredProduct` model, so the LLM schema never asks the model to invent them.

**5. How do you handle LLM failures and latency?**
Each call has a 60 s timeout and **one** SDK attempt. I found the SDK was retrying 503s internally for minutes: one answer took 248 s. After that, my own fallback goes through a model chain (`gemini-3.5-flash-lite → gemini-flash-lite-latest → gemini-3.5-flash`). Rows run concurrently under a semaphore of 4: in the benchmark with a simulated 200 ms model, throughput went from 4.80 to 18.53 rows/s.

**6. Did you fine-tune a model?**
No, on purpose. There is no GPU and about 27 labelled rows, far too little to fine-tune. Prompt + schema + rules reached about 97% F1, and the remaining errors were not the kind fine-tuning fixes (garbled units, invented values). If I had thousands of labelled rows, I would first try few-shot examples chosen by retrieval, then consider parameter-efficient tuning.

## RAG

**7. Explain your RAG pipeline.**
A LangGraph workflow: plan → retrieve → answer → check. **Plan** parses numeric constraints in code ("under 30 kg", "at least 1 kW") with unit conversion. **Retrieve** runs BM25 and embedding search and fuses them with reciprocal rank fusion, then applies the filters. **Answer** has Gemini return the answer text plus the ids of the products it cites. **Check** removes any cited product that was not retrieved and retries once if nothing valid is left.

**8. Why hybrid search instead of only embeddings?**
Part numbers and brand names are exact tokens, where BM25 is strong; descriptions need meaning, where embeddings are strong. Measured: Recall@5 went from 89.6% (keyword only) to 94.8% (hybrid + filters) on the dev questions, and from 92.7% to 100% on held-out questions.

**9. Why are numbers handled by code and not by the LLM?**
The evaluation showed the LLM cannot compare quantities across units. Asked for the lightest motor, it picked 11.5 kg over 19 lb (8.6 kg), even with the kg value written next to it. Now the LLM only decides which products are motors; code converts the units and picks the extreme.

**10. How did you avoid overfitting your RAG to your test questions?**
I wrote 12 held-out questions and committed them before further tuning. The first held-out run is the clean number: 90.0% of answers cited exactly the right products. It also exposed one failure that I then fixed, so I report the later run separately and do not treat it as clean.

**11. How do you prevent hallucinated citations?**
The check node keeps only ids that retrieval actually returned. In the agent, final ids must have appeared in a tool result. Unanswerable questions: 3/3 dev and 2/2 held-out were answered "not in the catalogue".

## Agents

**12. What is the difference between your RAG and your agent?**
RAG answers from the top-k retrieved products in one LLM call, so it cannot count or aggregate. The agent uses Gemini function calling over six tools (search, get, count, list, compare, final_answer) in a LangGraph loop. On 16 questions it got 16/16 against RAG's 5/16, but it used 54 LLM calls against RAG's 16 and had a 6.1 s median latency against 1.4 s. So RAG stays the default and the agent is a mode. The 16 questions were written by me, so I treat that as "handles question types RAG structurally can't", not as "100% accurate".

**13. How do you stop an agent from looping or going off the rails?**
A hard limit of 8 model calls, one nudge if it answers without calling `final_answer`, tool errors returned as results instead of exceptions, and the grounding check on cited ids. In the evaluation, 0 runs hit the step limit.

## Backend, data and security

**14. Why MongoDB and also PostgreSQL?**
The product record is a nested document that mirrors the LLM schema, which suits MongoDB. Reporting questions (fill rate per attribute, issues per brand) are joins and GROUP BYs, which suit SQL. So Mongo is the source of truth, and an idempotent sync copies products into three PostgreSQL tables managed by Alembic. The trade-off is eventual consistency, which is acceptable for analytics because the copy can always be rebuilt.

**15. How does authentication work?**
JWT (HS256, 60 min) after a scrypt password check with constant-time comparison. Unknown emails take the same time as wrong passwords, so attackers can't probe for valid emails. Three roles (viewer < reviewer < admin) are enforced by a FastAPI dependency, and every review records who made it. Endpoints that spend AI quota are rate limited per client IP with a sliding window. Behind Render's proxy, I take the last `X-Forwarded-For` entry, because the client can forge the earlier ones.

## Cloud and scaling

**16. Walk me through queue mode.**
`POST /api/jobs` writes the file to S3, records the job, sends an SQS message and returns 202. Workers long-poll the queue, run the pipeline and delete the message only after success. A failure makes the message reappear after the visibility timeout; after 3 receives SQS moves it to a dead-letter queue. SQS is at-least-once, so processing is idempotent: a duplicate message for a finished job is skipped.

**17. Did you deploy it on AWS?**
No. The code uses boto3 with the endpoint from configuration. It is tested in CI against moto (an in-process AWS emulator) and should run on LocalStack through the same endpoint setting, though I have only run it on moto so far. The Terraform (private encrypted bucket, queue + DLQ, least-privilege IAM) is checked with `terraform validate` in CI. I kept everything at zero cost.

**18. How does it scale?**
Measured with simulated LLM latency on moto: 16 catalogues took 14.11 s with 1 worker and 2.6 s with 8 workers, a **5.43× speedup**. It is not 8× because each job has fixed overhead. The honest caveat: the real ceiling is the Gemini request quota, which the benchmark does not model. In production I would scale workers on queue depth and buy quota before adding workers.

## Engineering practice

**19. How do you test LLM code without paying for API calls?**
Fake models behind small interfaces (`AgentModel`, `Answerer`, the extractor callable), so the graph logic, retries, guards and step limits are tested deterministically. The real-model runs are separate evaluation scripts whose outputs are frozen and re-scored in CI.

**20. What was the hardest bug?**
The RAG "sorting bug" in run 3. To answer "lightest motor", I sorted a wide candidate pool by weight **before** narrowing to the most relevant results. Lighter products of other kinds filled the six slots and pushed every motor out, so the system said "no motors in the catalogue". Fix: take the most relevant first, then sort. The evaluation caught it because "unanswerable" was a scored category with expected answers.

**21. What would break first under real load?**
The Gemini quota, then the single API process (that's what queue mode is for), then brute-force vector search beyond about 100k products (move to Atlas Vector Search or pgvector).
