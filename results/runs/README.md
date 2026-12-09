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
