# Ask your catalogue: RAG evaluation (heldout questions)

Generated 2026-12-09T18:38:59+00:00 at commit `3877b37` · answer model gemini-3.5-flash-lite · embeddings gemini-embedding-001 (768 dims) · corpus 25 products · 12 hand-labelled questions

## Retrieval

| Retriever | Recall@3 | Recall@5 | MRR |
|---|---|---|---|
| keyword (BM25) | 90.9% | 92.7% | 0.761 |
| semantic (embeddings) | 90.9% | 92.7% | 0.867 |
| hybrid (RRF) | 90.9% | 90.9% | 0.849 |
| hybrid + numeric filters + sorting | 96.4% | 100.0% | 1.000 |

## Answers (full LangGraph workflow)

| Metric | Value |
|---|---|
| Citation precision (answerable, n=10) | 95.0% |
| Citation recall | 100.0% |
| Exact product set | 90.0% |
| Abstained correctly (unanswerable, n=2) | 100.0% |
| Citations removed by the grounding guard | 0 |
| Ungrounded answers | 0 |
| LLM calls / retries / answered by rules alone | 12 / 0 / 0 |
| Gemini answer latency p50 / p95 | 2.35 s / 15.01 s |

## Per question

| Id | Type | Question | Cited | Expected (in corpus) | Result |
|---|---|---|---|---|---|
| h01 | lookup | Do you carry any gate valves? | riverside:8 | riverside:8 | exact |
| h02 | numeric | Which products weigh less than 1 kg? | harbor:9, harbor:15, riverside:6, riverside:9, harbor:4 | riverside:6, riverside:9, harbor:4, harbor:9, harbor:15 | exact |
| h03 | reasoning | What is the heaviest pump? | harbor:2 | harbor:2 | exact |
| h04 | semantic | I need to get rid of sewage from a basement. | riverside:12 | riverside:12 | exact |
| h05 | lookup | What brand makes the immersion heater? | harbor:8 | harbor:8 | exact |
| h06 | numeric | Which motors run at more than 2000 RPM? | harbor:6 | harbor:6 | exact |
| h07 | unanswerable | Do you sell welding machines? | none | should abstain | abstained |
| h08 | unanswerable | How many units of KV-BV-075 are in stock? | riverside:6 | should abstain | abstained |
| h09 | reasoning | Which valve has the highest pressure rating? | riverside:7 | riverside:7 | exact |
| h10 | lookup | Which products does Torrent make? | harbor:2, harbor:3, harbor:10 | harbor:2, harbor:3, harbor:10 | exact (not in corpus: harbor:16) |
| h11 | numeric | Which fans run on 120 V? | harbor:7 | harbor:7 | exact |
| h12 | semantic | Something to keep air flowing through a duct. | harbor:11, harbor:7 | harbor:11 | P 0.50 / R 1.00 |
