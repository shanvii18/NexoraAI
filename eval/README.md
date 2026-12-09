# Evaluation

Measures how well NEXORA turns supplier rows into correct product records,
using **real Gemini calls** and **hand-labelled gold data**. Results are in
[`results/metrics.md`](../results/metrics.md) and [`results/metrics.json`](../results/metrics.json).

## Run it (Windows PowerShell, from the repo root)

```powershell
$env:OPENBLAS_NUM_THREADS=1
backend\.venv\Scripts\python.exe eval\run_eval.py             # calls Gemini (needs GEMINI_API_KEY in backend\.env)
backend\.venv\Scripts\python.exe eval\run_eval.py --rescore   # re-score saved predictions, no API calls
backend\.venv\Scripts\python.exe eval\test_scoring.py         # checks for the scoring rules
```

A full run takes a few minutes on the free tier. Every raw and final product is saved
to `results/eval_predictions.json`, so the scoring can be audited or changed without
paying for new calls. CI re-scores those predictions and fails if `metrics.json` changes.

## Data

| File | Rows | Role |
|---|---|---|
| `public/samples/riverside_supply_catalogue.csv` | 14 (1 duplicate) | **Development**: the demo sample. The pipeline was built while looking at it. |
| `eval/data/harbor_industrial_catalogue.csv` | 15 (1 duplicate) | **Held-out**: written afterwards, with different headers (`Part No.`, `Make`, `Wt`) and specs buried in free text. |

All brands are fictional.

## Labelling guide

Gold labels are in `eval/gold/*.gold.json`, keyed by source row (the header is row 1).

- **Identity:** `manufacturer_part_number`, `brand_name` and `manufacturer_name`, exactly as the supplier wrote them. A blank cell is labelled `null`: the correct output is *no value*, not a guess.
- **Attributes:** one canonical key per fact (`voltage`, `power`, `size`, `pressure`, `weight`, `flow`, `speed`, `temperature`, `noise`, `length`). Each value is written as `number unit`, using NEXORA's canonical units (`V`, `hp`, `kW`, `in`, `mm`, `psi`, `bar`, `lb`, `kg`, `GPM`, `RPM`, `°C`, `dBA`, `ft`). Fractions become decimals (`1-1/2 in` → `1.5 in`). When two answers are equally correct, both are accepted (e.g. a `19 mm` size column with a `3/4"` description).
- **Facts in the description count** when they are clear (e.g. `1800 RPM`). Material, phase and application are not labelled; when predicted, they are reported as *unscored extras*.
- **Status:** what the documented rules should produce from a perfect extraction:
  - `NEEDS_REVIEW` when an identity field is blank;
  - `WARNING` when a value has a unit that is wrong for the attribute (a voltage in inches) or cannot be verified (`90L frame`);
  - `VALID` otherwise.
- **Exact duplicate rows** are not labelled; they must be skipped.

## Metrics

| Metric | Definition |
|---|---|
| Identity accuracy | Exact match after ignoring case, extra spaces and a trailing full stop |
| Invented identity values | Gold is blank but the system filled something in (hallucination) |
| Attribute recall | Labelled attributes found with the right value ÷ labelled attributes |
| Attribute precision | Predicted attributes with the right value ÷ predicted attributes whose key is labelled for that row |
| Status accuracy | Predicted status = gold status |
| Review routing | Rows that need a human (gold not `VALID`): recall = share flagged; precision = share of flags that were real |
| LLM latency | Wall-clock time of each Gemini call, including retries (p50 / p95) |

**AI only vs AI + rules.** Each row is scored twice from the same run: once on the
model's raw output and once on the final record after the unit normalizer and
validator. The difference is what the rule engine contributes.

## Limitations

- 27 labelled rows is a small sample: one error moves a metric by several points. Treat the numbers as indicative.
- One person wrote the labels, so there is no inter-annotator agreement.
- Free-tier latency depends on Google's load and your quota, so it varies between runs.
