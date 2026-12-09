# Archived evaluation runs

`results/metrics.json` is always the latest run. Earlier runs are kept here so that
run-to-run variation can be checked rather than taken on trust.

| Run | Model outputs generated | Scored with | Notes |
|---|---|---|---|
| `2026-12-08-run1` | code at `434914b` plus the evaluation code before it was committed | the current rules and scoring (`--rescore --run-dir results/runs/2026-12-08-run1`) | 0 rows failed; median LLM call 7.5–8.1 s |
| latest (`results/metrics.json`) | commit `6304f85` | the current rules and scoring (`--rescore`) | 2 rows failed after all retries (free-tier rate limit); median LLM call about 22 s |

Re-score an archived run with the current rules (no API calls):
`eval\run_eval.py --rescore --run-dir results/runs/2026-12-08-run1`. CI does this for every run
and fails if any file under `results/` changes.

## Ask your catalogue (RAG) runs

`results/rag_metrics.*` (dev questions) and `results/rag_heldout_metrics.*` (held-out questions)
are the latest. The folders below keep the metrics of earlier runs as a record; their frozen
model outputs were replaced by later runs, so (unlike the extraction runs) they are not re-scored.

| Run | Code change before it | Exact answers | Notes |
|---|---|---|---|
| `rag-2026-12-09-run1` | first version | 86.4% | q14: model picked 11.5 kg over 19 lb as "lightest" |
| `rag-2026-12-09-run2` | base-unit note in product text ("19 lb (≈ 8.62 kg)") | 81.8% | did not fix q14; q05 listed pumps as motors (worse) |
| `rag-2026-12-09-run3` | superlatives sorted by code; product-type prompt rule | 81.8% | bug: sorted pool held no motors for q14 |
| `rag-heldout-2026-12-09-run1` | same as run 3; first held-out run (clean) | 90.0% | h03: model picked "46 lb" over "31 kg" as heaviest |
| latest dev (run 4) / held-out run 2 | relevance first then sort; code picks the extreme | 90.9% / 90.0% | held-out run 2 is not clean (fix informed by held-out run 1) |
