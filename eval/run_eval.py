"""
Evaluate NEXORA end to end against hand-labelled gold data.

Runs the real pipeline (real Gemini calls, no database) over every catalogue
in ``eval/gold/``, then scores identity fields, attributes, validation status
and latency. Writes:

* ``results/eval_predictions.json``: every raw model output (re-scorable offline)
* ``results/metrics.json``: all metrics, machine-readable
* ``results/metrics.md``: the same, as a table for humans

Usage (Windows PowerShell, from the repo root):

    $env:OPENBLAS_NUM_THREADS=1
    backend\\.venv\\Scripts\\python.exe eval\\run_eval.py            # calls Gemini
    backend\\.venv\\Scripts\\python.exe eval\\run_eval.py --rescore  # no API calls

"AI only" scores the model's own output before NEXORA's rule engine runs;
"AI + rules" scores the final product, so the difference is the measured
contribution of the normalizer and validator.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.core.config import settings  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.services.gemini import extract_product  # noqa: E402
from app.services.column_mapper import map_columns  # noqa: E402
from app.services.ingestion import read_catalogue_file, validate_extension  # noqa: E402
from app.services.normalizer import normalize_product  # noqa: E402
from app.services.pipeline import PipelineRowStatus, _row_to_dict, run_pipeline  # noqa: E402
from app.services.validation import enforce_identity_provenance, validate_product  # noqa: E402
from scoring import (  # noqa: E402
    merge_counts,
    percentile,
    score_attributes,
    score_identity,
    score_status,
)

GOLD_DIR = ROOT / "eval" / "gold"
RESULTS = ROOT / "results"


class _ModelCounter(logging.Handler):
    """Counts 'Gemini model X answered' debug lines to report which model served."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        if record.msg == "Gemini model %s answered" and record.args:
            model = str(record.args[0])
            with self._lock:
                self.counts[model] = self.counts.get(model, 0) + 1


async def predict_dataset(gold: dict[str, Any], concurrency: int) -> dict[str, Any]:
    """Run the pipeline on one catalogue and capture every product and timing."""
    path = ROOT / gold["file"]
    latencies: list[float] = []
    lock = threading.Lock()

    def timed_extractor(row: dict[str, Any], mappings: list[Any]) -> Product:
        started = time.perf_counter()
        try:
            return extract_product(row, mappings)
        finally:
            with lock:
                latencies.append(time.perf_counter() - started)

    rows: dict[str, dict[str, Any]] = {}

    def capture(source_row: int, raw: Product, _final: Product) -> None:
        # Only the model's output is frozen. The rule engine is re-applied at
        # scoring time, so --rescore also tests the current rules.
        rows[str(source_row)] = {"raw": raw.model_dump(mode="json", by_alias=True)}

    result = await run_pipeline(
        path.read_bytes(),
        path.name,
        extractor=timed_extractor,
        persist=False,
        concurrency=concurrency,
        on_product=capture,
    )
    return {
        "dataset": gold["dataset"],
        "total_rows": result.total_rows,
        "duration_s": result.duration_s,
        "latencies_s": [round(x, 3) for x in latencies],
        "skipped_rows": [r.row_index for r in result.rows if r.status == PipelineRowStatus.SKIPPED],
        "failed_rows": {
            str(r.row_index): r.error for r in result.rows if r.status == PipelineRowStatus.ERROR
        },
        "rows": rows,
    }


def load_source(relative_path: str) -> tuple[dict[str, dict[str, Any]], list[Any]]:
    """Supplier rows keyed by source row (header = 1) and the column mappings,
    read with the same functions the pipeline uses."""
    path = ROOT / relative_path
    frame = read_catalogue_file(path.read_bytes(), validate_extension(path.name))
    rows = {str(i + 2): _row_to_dict(row) for i, (_, row) in enumerate(frame.iterrows())}
    return rows, map_columns([str(c) for c in frame.columns])


def apply_rules(
    raw: dict[str, Any], row: dict[str, Any], mappings: list[Any]
) -> tuple[dict[str, Any], str | None]:
    """
    Rebuild what the pipeline produces from one saved model output: the same
    enforce_identity_provenance -> normalize_product -> validate_product calls
    as app/services/pipeline.py.

    Returns (final product, final status).
    """
    product = Product.model_validate(raw)
    enforce_identity_provenance(product, row, mappings)
    final = validate_product(normalize_product(product))
    status = final.quality.validation_status
    return final.model_dump(mode="json", by_alias=True), status.value if status else None


def score_dataset(gold: dict[str, Any], pred: dict[str, Any]) -> dict[str, Any]:
    """All metrics for one catalogue."""
    gold_rows = gold["rows"]
    raw = {row: p["raw"] for row, p in pred["rows"].items()}
    source_rows, mappings = load_source(gold["file"])
    applied = {
        row: apply_rules(product, source_rows[row], mappings) for row, product in raw.items()
    }
    final = {row: a[0] for row, a in applied.items()}
    latencies = pred["latencies_s"]
    processed = len(pred["rows"])
    return {
        "dataset": gold["dataset"],
        "role": gold["role"],
        "rows_in_file": pred["total_rows"],
        "rows_labelled": len(gold_rows),
        "rows_processed": processed,
        "rows_failed": len(pred["failed_rows"]),
        "failed_rows": pred["failed_rows"],
        "duplicates": {
            "expected": sorted(gold["expected_skipped_rows"]),
            "skipped": sorted(pred["skipped_rows"]),
            "correct": sorted(gold["expected_skipped_rows"]) == sorted(pred["skipped_rows"]),
        },
        "identity": score_identity(gold_rows, final),
        # Same check on the model's own output, before the provenance rule.
        "identity_model_output": score_identity(gold_rows, raw),
        "attributes": {
            "ai_only": score_attributes(gold_rows, raw, normalized=False),
            "ai_plus_rules": score_attributes(gold_rows, final, normalized=True),
        },
        # Status exists only once rules run, so it is scored for the full system.
        "status": score_status(gold_rows, {row: a[1] for row, a in applied.items()}),
        "latency": {
            "llm_calls": len(latencies),
            "p50_s": percentile(latencies, 50),
            "p95_s": percentile(latencies, 95),
            "mean_s": round(sum(latencies) / len(latencies), 3) if latencies else None,
            "wall_clock_s": pred["duration_s"],
            "rows_per_min": round(60 * processed / pred["duration_s"], 2)
            if pred["duration_s"]
            else None,
        },
    }


def overall(datasets: list[dict[str, Any]]) -> dict[str, Any]:
    """Micro-averaged headline numbers across all datasets."""
    ident = [d["identity"] for d in datasets]
    id_fields = [f for i in ident for f in i["fields"].values()]

    def attrs(mode: str) -> dict[str, Any]:
        parts = [d["attributes"][mode] for d in datasets]
        precision = merge_counts(parts, "predicted_correct", "predicted_scored")
        recall = merge_counts(parts, "found_correct", "gold_attributes")
        f1 = (
            round(2 * precision * recall / (precision + recall), 4)
            if precision and recall
            else None
        )
        return {"precision": precision, "recall": recall, "f1": f1,
                "gold_attributes": sum(p["gold_attributes"] for p in parts)}

    def status() -> dict[str, Any]:
        parts = [d["status"] for d in datasets]
        routing = [p["review_routing"] for p in parts]
        return {
            "accuracy": merge_counts(parts, "correct", "rows"),
            "review_precision": merge_counts(routing, "true_flagged", "flagged"),
            "review_recall": merge_counts(routing, "true_flagged", "should_flag"),
        }

    latencies = [d["latency"] for d in datasets]
    return {
        "rows_labelled": sum(d["rows_labelled"] for d in datasets),
        "rows_processed": sum(d["rows_processed"] for d in datasets),
        "rows_failed": sum(d["rows_failed"] for d in datasets),
        "duplicates_correct": all(d["duplicates"]["correct"] for d in datasets),
        "identity_accuracy": merge_counts(id_fields, "correct", "total"),
        "identity_hallucinated": sum(i["hallucinated"] for i in ident),
        "identity_hallucinated_by_model": sum(
            d["identity_model_output"]["hallucinated"] for d in datasets
        ),
        "identity_blank_fields": sum(i["blank_fields_in_gold"] for i in ident),
        "attributes_ai_only": attrs("ai_only"),
        "attributes_ai_plus_rules": attrs("ai_plus_rules"),
        "status": status(),
        "llm_latency_p50_s_by_dataset": [x["p50_s"] for x in latencies],
        "llm_latency_p95_s_by_dataset": [x["p95_s"] for x in latencies],
    }


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def to_markdown(metrics: dict[str, Any]) -> str:
    """Human-readable summary of metrics.json."""
    o = metrics["overall"]
    lines = [
        "# NEXORA evaluation results",
        "",
        f"Generated {metrics['generated_at']} by `eval/run_eval.py` "
        f"(commit `{metrics['git_commit']}`). Models served: {metrics['models_served']}.",
        "",
        f"Labelled rows: **{o['rows_labelled']}** across {len(metrics['datasets'])} catalogues "
        f"({o['rows_processed']} processed, {o['rows_failed']} failed).",
        "",
        "| Metric | AI only | AI + rules (NEXORA) |",
        "|---|---|---|",
        f"| Attribute precision | {_pct(o['attributes_ai_only']['precision'])} "
        f"| {_pct(o['attributes_ai_plus_rules']['precision'])} |",
        f"| Attribute recall | {_pct(o['attributes_ai_only']['recall'])} "
        f"| {_pct(o['attributes_ai_plus_rules']['recall'])} |",
        f"| Attribute F1 | {_pct(o['attributes_ai_only']['f1'])} "
        f"| {_pct(o['attributes_ai_plus_rules']['f1'])} |",
        "",
        "Attribute values are compared in canonical form (`38 lb`, `120 V`): *AI only* is the "
        "model's output as written; *AI + rules* is after NEXORA's unit normalizer.",
        "",
        f"- Status accuracy (VALID / WARNING / NEEDS_REVIEW): **{_pct(o['status']['accuracy'])}**",
        f"- Rows needing a human that were sent to review: **{_pct(o['status']['review_recall'])}** "
        f"(precision {_pct(o['status']['review_precision'])})",
        f"- Identity field accuracy (part number, brand, manufacturer): **{_pct(o['identity_accuracy'])}**",
        f"- Identity values invented where the supplier left a blank: by the model "
        f"**{o['identity_hallucinated_by_model']} of {o['identity_blank_fields']}**, "
        f"in the final output **{o['identity_hallucinated']}** (the provenance rule clears them)",
        f"- Exact duplicates detected correctly: **{'yes' if o['duplicates_correct'] else 'no'}**",
        "",
        "## Per catalogue",
        "",
        "| Catalogue | Role | Rows | Attr F1 (AI+rules) | Status acc. | LLM p50 / p95 |",
        "|---|---|---|---|---|---|",
    ]
    for d in metrics["datasets"]:
        lat = d["latency"]
        lines.append(
            f"| {d['dataset']} | {d['role'].split(':')[0]} | {d['rows_processed']} "
            f"| {_pct(d['attributes']['ai_plus_rules']['f1'])} "
            f"| {_pct(d['status']['accuracy'])} "
            f"| {lat['p50_s']} s / {lat['p95_s']} s |"
        )
    lines += [
        "",
        "Latency is the wall-clock time of one free-tier Gemini call (including retries), "
        "measured on the run above; it depends on network and quota and will vary.",
        "",
        "Every error is listed in `results/metrics.json` (`errors` arrays) so each number can be audited.",
    ]
    return "\n".join(lines) + "\n"


def _git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
            text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--rescore", action="store_true",
                        help="Score saved predictions again without calling Gemini")
    parser.add_argument("--concurrency", type=int, default=settings.pipeline_concurrency)
    parser.add_argument("--run-dir", type=Path, default=RESULTS,
                        help="Folder holding eval_predictions.json and receiving metrics "
                        "(default: results/; archived runs live in results/runs/)")
    args = parser.parse_args()

    golds = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(GOLD_DIR.glob("*.gold.json"))]
    out_dir: Path = args.run_dir if args.run_dir.is_absolute() else ROOT / args.run_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    predictions_path = out_dir / "eval_predictions.json"

    if args.rescore:
        saved = json.loads(predictions_path.read_text(encoding="utf-8"))
        predictions, meta = saved["datasets"], saved["meta"]
    else:
        if not settings.gemini_api_key:
            print("GEMINI_API_KEY is not set (backend/.env). Use --rescore to reuse saved predictions.")
            return 2
        counter = _ModelCounter()
        gemini_logger = logging.getLogger("app.services.gemini")
        gemini_logger.setLevel(logging.DEBUG)
        gemini_logger.addHandler(counter)
        predictions = {}
        for gold in golds:
            print(f"Running {gold['dataset']} ({len(gold['rows'])} labelled rows)...", flush=True)
            predictions[gold["dataset"]] = asyncio.run(predict_dataset(gold, args.concurrency))
        meta = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "git_commit": _git_commit(),
            "model_chain": settings.gemini_model_chain,
            "models_served": counter.counts,
            "concurrency": args.concurrency,
        }
        predictions_path.write_text(
            json.dumps({"meta": meta, "datasets": predictions}, indent=2, ensure_ascii=False),
            encoding="utf-8",
            newline="\n",  # LF on every OS, so CI's re-score diff is byte-exact
        )

    datasets = [score_dataset(g, predictions[g["dataset"]]) for g in golds]
    metrics = {**meta, "datasets": datasets, "overall": overall(datasets)}
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    (out_dir / "metrics.md").write_text(to_markdown(metrics), encoding="utf-8", newline="\n")
    print(to_markdown(metrics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
