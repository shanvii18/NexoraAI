# NEXORA evaluation results

Generated 2026-12-08T21:01:30+00:00 by `eval/run_eval.py` (commit `6304f85`). Models served: {'gemini-3.5-flash-lite': 9, 'gemini-3.5-flash': 13, 'gemini-flash-lite-latest': 3}.

Labelled rows: **27** across 2 catalogues (25 processed, 2 failed).

| Metric | AI only | AI + rules (NEXORA) |
|---|---|---|
| Attribute precision | 72.8% | 96.7% |
| Attribute recall | 75.3% | 97.7% |
| Attribute F1 | 74.0% | 97.2% |

Attribute values are compared in canonical form (`38 lb`, `120 V`): *AI only* is the model's output as written; *AI + rules* is after NEXORA's unit normalizer.

- Status accuracy (VALID / WARNING / NEEDS_REVIEW): **96.0%**
- Rows needing a human that were sent to review: **100.0%** (precision 83.3%)
- Identity field accuracy (part number, brand, manufacturer): **100.0%**
- Identity values invented where the supplier left a blank: by the model **1 of 4**, in the final output **0** (the provenance rule clears them)
- Exact duplicates detected correctly: **yes**

## Per catalogue

| Catalogue | Role | Rows | Attr F1 (AI+rules) | Status acc. | LLM p50 / p95 |
|---|---|---|---|---|---|
| harbor_industrial_catalogue | held-out | 13 | 96.8% | 92.3% | 22.394 s / 30.56 s |
| riverside_supply_catalogue | development | 12 | 97.6% | 100.0% | 22.282 s / 32.618 s |

Latency is the wall-clock time of one free-tier Gemini call (including retries), measured on the run above; it depends on network and quota and will vary.

Every error is listed in `results/metrics.json` (`errors` arrays) so each number can be audited.
