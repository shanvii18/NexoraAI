# Ask your catalogue: RAG evaluation

Generated 2026-12-09T18:22:03+00:00 at commit `0aafdd8` · answer model gemini-3.5-flash-lite · embeddings gemini-embedding-001 (768 dims) · corpus 25 products · 25 hand-labelled questions

## Retrieval

| Retriever | Recall@3 | Recall@5 | MRR |
|---|---|---|---|
| keyword (BM25) | 81.5% | 89.6% | 0.862 |
| semantic (embeddings) | 90.2% | 92.2% | 0.935 |
| hybrid (RRF) | 90.2% | 94.8% | 0.935 |
| hybrid + numeric filters | 91.1% | 94.8% | 0.935 |

## Answers (full LangGraph workflow)

| Metric | Value |
|---|---|
| Citation precision (answerable, n=22) | 85.6% |
| Citation recall | 90.9% |
| Exact product set | 81.8% |
| Abstained correctly (unanswerable, n=3) | 100.0% |
| Citations removed by the grounding guard | 0 |
| Ungrounded answers | 0 |
| LLM calls / retries / answered by rules alone | 23 / 0 / 2 |
| Gemini answer latency p50 / p95 | 2.47 s / 38.96 s |

## Per question

| Id | Type | Question | Cited | Expected (in corpus) | Result |
|---|---|---|---|---|---|
| q01 | lookup | Which submersible pumps do you have? | riverside:12, riverside:11 | riverside:11, riverside:12 | exact |
| q02 | lookup | Show me all Kestrel valves. | harbor:14, riverside:8, riverside:7, riverside:6 | riverside:6, riverside:7, riverside:8, harbor:14 | exact |
| q03 | lookup | What is the part number of the stainless steel ball valve? | riverside:7 | riverside:7 | exact |
| q04 | numeric | Which pumps weigh under 30 kg? | riverside:11, harbor:3, riverside:12, riverside:2, riverside:3 | riverside:2, riverside:3, riverside:11, riverside:12, harbor:3 | exact (not in corpus: harbor:16) |
| q05 | numeric | Which motors are rated above 1 kW? | riverside:5, harbor:5, riverside:3, harbor:13, riverside:2, harbor:2 | riverside:5, harbor:5 | P 0.33 / R 1.00 |
| q06 | numeric | Which products run on 230 V? | riverside:12, harbor:6, harbor:11, harbor:13, riverside:3 | riverside:3, riverside:12, harbor:6, harbor:11, harbor:13 | exact (not in corpus: riverside:15) |
| q07 | lookup | Do you sell PVC fittings? | riverside:10, riverside:9 | riverside:9, riverside:10 | exact |
| q08 | numeric | Which valves are rated above 500 psi? | riverside:7, riverside:6 | riverside:6, riverside:7 | exact |
| q09 | numeric | Which products can handle temperatures above 100 °C? | none | harbor:15 | P 0.00 / R 0.00 |
| q10 | lookup | Which fans do you have? | harbor:7, harbor:11 | harbor:7, harbor:11 | exact |
| q11 | semantic | I need a pump for a flooded basement. | riverside:11, riverside:12 | riverside:11 | P 0.50 / R 1.00 |
| q12 | semantic | Something to heat water inside a tank. | harbor:8 | harbor:8 | exact |
| q13 | lookup | Which items come from Brightline Controls? | harbor:15, harbor:4, harbor:9 | harbor:4, harbor:9, harbor:15 | exact |
| q14 | reasoning | What is the lightest motor in the catalogue? | harbor:6 | riverside:4 | P 0.00 / R 0.00 |
| q15 | numeric | Do you have a 5 HP air compressor? | harbor:13 | harbor:13 | exact |
| q16 | semantic | Show me equipment for measuring pressure. | harbor:9 | harbor:9 | exact |
| q17 | numeric | Which pumps need 115 V or less? | harbor:3, riverside:11 | riverside:11, harbor:3 | exact |
| q18 | unanswerable | Do you sell solar panels? | none | should abstain | abstained |
| q19 | unanswerable | What is the price of the AFT-CP-150 pump? | riverside:2 | should abstain | abstained |
| q20 | unanswerable | Which pumps are rated above 500 V? | none | should abstain | abstained |
| q21 | lookup | Which motors are made by Orbit Drives? | harbor:6, harbor:5 | harbor:5, harbor:6 | exact |
| q22 | lookup | Find the 1 inch bronze gate valve. | riverside:8 | riverside:8 | exact |
| q23 | numeric | Which items weigh more than 40 kg? | harbor:5 | harbor:5 | exact (not in corpus: riverside:15) |
| q24 | semantic | What can I use to move air out of a room? | harbor:7, harbor:11 | harbor:7, harbor:11 | exact |
| q25 | lookup | What is the coil voltage of HX-SOL-24? | harbor:4 | harbor:4 | exact |
