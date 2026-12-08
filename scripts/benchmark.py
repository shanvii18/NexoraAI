"""
Pipeline throughput benchmark.

Measures records/second of the NEXORA enrichment pipeline on a synthetic
catalogue. The Gemini call is replaced by a *simulated* extractor that
sleeps for a fixed latency per row, so results are repeatable and free.
The simulated latency is a parameter, not a measurement of Gemini itself;
it is stored in the output JSON so nobody mistakes it for one.

Usage (PowerShell, from the repo root):
    backend\\.venv\\Scripts\\python.exe scripts\\benchmark.py --label before
    backend\\.venv\\Scripts\\python.exe scripts\\benchmark.py --label after --rows 100

Output: results/benchmark_<label>.json
"""

from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
RESULTS_DIR = REPO_ROOT / "results"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.models.mapping import ColumnMappingResult  # noqa: E402
from app.models.product import (  # noqa: E402
    AttributeStatus,
    Product,
    ProductAttribute,
)
from app.services.pipeline import run_pipeline  # noqa: E402

BRANDS: tuple[tuple[str, str], ...] = (
    ("Acme", "Acme Industrial"),
    ("Grundfos", "Grundfos Pumps Corp"),
    ("Baldor", "ABB Baldor"),
    ("Nibco", "NIBCO Inc"),
)
PRODUCTS: tuple[str, ...] = ("Centrifugal Pump", "Ball Valve", "AC Motor", "Pipe Elbow")
VOLTAGES: tuple[str, ...] = ("120 V", "240 volts", "480V", "")


def build_synthetic_csv(rows: int) -> bytes:
    """Return a deterministic supplier CSV with ``rows`` data rows."""
    lines = ["MPN,Brand,Manufacturer,Description,Voltage"]
    for i in range(rows):
        brand, manufacturer = BRANDS[i % len(BRANDS)]
        lines.append(
            f"MPN-{i:05d},{brand},{manufacturer},"
            f"{PRODUCTS[i % len(PRODUCTS)]},{VOLTAGES[i % len(VOLTAGES)]}"
        )
    return ("\n".join(lines) + "\n").encode("utf-8")


def make_simulated_extractor(latency_s: float) -> Any:
    """Build a stand-in for the Gemini extractor that sleeps ``latency_s`` per row."""

    def extractor(row: dict[str, Any], mappings: list[ColumnMappingResult]) -> Product:
        if latency_s > 0:
            time.sleep(latency_s)
        product = Product()
        product.identity.manufacturer_name = row.get("Manufacturer")
        product.identity.brand_name = row.get("Brand")
        product.identity.manufacturer_part_number = row.get("MPN")
        product.identity.product_name = row.get("Description")
        voltage = row.get("Voltage")
        if voltage:
            product.attributes.append(
                ProductAttribute(
                    label="Voltage",
                    raw_value=voltage,
                    status=AttributeStatus.EXTRACTED,
                    confidence=0.9,
                )
            )
        return product

    return extractor


def run_once(content: bytes, latency_s: float) -> float:
    """Run the pipeline once and return wall-clock seconds."""
    extractor = make_simulated_extractor(latency_s)
    start = time.perf_counter()
    result = run_pipeline(
        content=content, filename="benchmark.csv", extractor=extractor, persist=False
    )
    if inspect.isawaitable(result):  # works for both the sync and async pipeline
        result = asyncio.run(result)
    elapsed = time.perf_counter() - start
    if result.failed:
        raise RuntimeError(f"{result.failed} rows failed during benchmark")
    return elapsed


def git_commit() -> str:
    """Return the short commit hash the benchmark ran on."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, text=True
        ).strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--label", required=True, help="e.g. before / after")
    parser.add_argument("--rows", type=int, default=50)
    parser.add_argument("--latency-ms", type=float, default=200.0)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()

    content = build_synthetic_csv(args.rows)
    scenarios: dict[str, float] = {
        "simulated_llm_latency": args.latency_ms / 1000,
        "zero_latency_overhead": 0.0,
    }

    output: dict[str, Any] = {
        "label": args.label,
        "commit": git_commit(),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "rows": args.rows,
        "repeats": args.repeats,
        "note": (
            "Extractor is SIMULATED (time.sleep), not a real Gemini call. "
            "persist=False. Median of repeats."
        ),
        "scenarios": {},
    }

    for name, latency_s in scenarios.items():
        timings = [run_once(content, latency_s) for _ in range(args.repeats)]
        median_s = statistics.median(timings)
        output["scenarios"][name] = {
            "simulated_latency_ms": latency_s * 1000,
            "wall_seconds_median": round(median_s, 4),
            "wall_seconds_all": [round(t, 4) for t in timings],
            "records_per_second": round(args.rows / median_s, 2),
        }
        print(f"{name:<24} {args.rows / median_s:>9.2f} records/s  (median {median_s:.3f}s)")

    RESULTS_DIR.mkdir(exist_ok=True)
    out_path = RESULTS_DIR / f"benchmark_{args.label}.json"
    out_path.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {out_path.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
