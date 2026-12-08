# NEXORA evaluation results

Generated 2026-12-08T20:48:44+00:00 by `eval/run_eval.py` (commit `434914b`). Models served: {'gemini-3.5-flash-lite': 22, 'gemini-3.5-flash': 5}.

Labelled rows: **27** across 2 catalogues (27 processed, 0 failed).

| Metric | AI only | AI + rules (NEXORA) |
|---|---|---|
| Attribute precision | 74.7% | 99.0% |
| Attribute recall | 74.7% | 96.7% |
| Attribute F1 | 74.7% | 97.8% |

Attribute values are compared in canonical form (`38 lb`, `120 V`): *AI only* is the model's output as written; *AI + rules* is after NEXORA's unit normalizer.

- Status accuracy (VALID / WARNING / NEEDS_REVIEW): **92.6%**
- Rows needing a human that were sent to review: **100.0%** (precision 75.0%)
- Identity field accuracy (part number, brand, manufacturer): **100.0%**
- Identity values invented where the supplier left a blank: by the model **0 of 4**, in the final output **0** (the provenance rule clears them)
- Exact duplicates detected correctly: **yes**

## Per catalogue

| Catalogue | Role | Rows | Attr F1 (AI+rules) | Status acc. | LLM p50 / p95 |
|---|---|---|---|---|---|
| harbor_industrial_catalogue | held-out | 14 | 97.0% | 92.9% | 8.13 s / 28.339 s |
| riverside_supply_catalogue | development | 13 | 98.8% | 92.3% | 7.495 s / 29.481 s |

Latency is the wall-clock time of one free-tier Gemini call (including retries), measured on the run above; it depends on network and quota and will vary.

Every error is listed in `results/metrics.json` (`errors` arrays) so each number can be audited.
