"""
Horizontal scaling benchmark for queue mode (S3 -> SQS -> N workers).

Puts the same batch of catalogues on the queue, then drains it with 1, 2, 4
and 8 workers and measures wall time. Every job goes through the real code
path: ``submit_job`` uploads to S3 and enqueues, and each worker runs
``worker_loop`` -> ``process_message`` -> the real ``run_pipeline``.

What is simulated, and stated in the output:
- AWS is moto, in-process (no network, no account).
- The Gemini call is a ``time.sleep`` of ``--latency`` seconds per row, as in
  scripts/benchmark.py. It is a parameter, not a measurement of Gemini.
- Workers are threads in one process. Real workers would be processes or
  containers; the work is I/O-bound (waiting on the LLM), so threads show the
  same queue behaviour.
- The Gemini free-tier request quota is NOT modelled. In production the
  quota, not the number of workers, sets the ceiling.

Usage (PowerShell, from the repo root):
    backend\\.venv\\Scripts\\python.exe scripts\\scaling_benchmark.py

Output: results/scaling.json and results/scaling.md
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_ROOT = REPO_ROOT / "backend"
RESULTS_DIR = REPO_ROOT / "results"
SAMPLE = REPO_ROOT / "public" / "samples" / "riverside_supply_catalogue.csv"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Fake credentials for the emulator only; moto never contacts AWS.
for _key, _value in {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing", "AWS_DEFAULT_REGION": "us-east-1"}.items():
    os.environ.setdefault(_key, _value)

import boto3  # noqa: E402
from moto import mock_aws  # noqa: E402

from app.cloud.aws import CatalogueStore, JobQueue  # noqa: E402
from app.cloud.jobs import InMemoryJobStore, submit_job, worker_loop  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.models.product import AttributeStatus, Product, ProductAttribute  # noqa: E402
from app.services.pipeline import run_pipeline  # noqa: E402


def make_runner(latency_s: float) -> Any:
    """The worker's job function: the real pipeline with a simulated extractor."""

    def extractor(row: dict[str, Any], mappings: list[Any]) -> Product:
        time.sleep(latency_s)  # stands in for one Gemini call
        product = Product()
        product.identity.manufacturer_part_number = str(row.get("Mfr Part #") or "") or None
        product.identity.product_name = str(row.get("Item Description") or "") or None
        product.attributes = [ProductAttribute(label="Voltage", raw_value=str(row.get("Voltage") or ""), status=AttributeStatus.EXTRACTED)]
        return product

    def run(content: bytes, filename: str) -> dict[str, Any]:
        result = asyncio.run(run_pipeline(content, filename, extractor=extractor, persist=False))
        return {"total_rows": result.total_rows, "succeeded": result.succeeded}

    return run


def drain(workers: int, jobs: int, content: bytes, latency_s: float) -> dict[str, Any]:
    """Fresh queue, ``jobs`` messages, ``workers`` consumers; returns timings."""
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        sqs = boto3.client("sqs", region_name="us-east-1")
        s3.create_bucket(Bucket="nexora-bench")
        url = sqs.create_queue(QueueName="nexora-bench", Attributes={"VisibilityTimeout": "300"})["QueueUrl"]
        store, queue, job_store = CatalogueStore("nexora-bench", s3), JobQueue(url, sqs), InMemoryJobStore()
        for i in range(jobs):
            submit_job(f"catalogue_{i}.csv", content, store, queue, job_store)

        run = make_runner(latency_s)
        # One client pair per worker, created up front (client creation is not thread-safe).
        clients = [
            (CatalogueStore("nexora-bench", boto3.client("s3", region_name="us-east-1")),
             JobQueue(url, boto3.client("sqs", region_name="us-east-1")))
            for _ in range(workers)
        ]
        counts: list[dict[str, int]] = []
        lock = threading.Lock()

        def work(store_i: CatalogueStore, queue_i: JobQueue) -> None:
            result = worker_loop(store_i, queue_i, job_store, run, wait_s=0, idle_exit_after=1)
            with lock:
                counts.append(result)

        threads = [threading.Thread(target=work, args=pair) for pair in clients]
        start = time.perf_counter()
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        elapsed = time.perf_counter() - start

        done = sum(c["done"] for c in counts)
        statuses = {job["status"] for job in job_store.jobs.values()}
        if done != jobs or statuses != {"done"} or queue.depth() != 0:
            raise RuntimeError(f"{workers} workers: done={done}/{jobs}, statuses={statuses}")
        per_worker = sorted(c["done"] for c in counts)
    return {
        "workers": workers,
        "seconds": round(elapsed, 2),
        "jobs_per_minute": round(jobs / elapsed * 60, 1),
        "jobs_per_worker": per_worker,
    }


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=REPO_ROOT, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jobs", type=int, default=16, help="catalogues on the queue")
    parser.add_argument("--latency", type=float, default=0.2, help="simulated seconds per row (one LLM call)")
    parser.add_argument("--workers", default="1,2,4,8")
    args = parser.parse_args()

    content = SAMPLE.read_bytes()
    rows = len(content.decode("utf-8").strip().splitlines()) - 1
    worker_counts = [int(w) for w in args.workers.split(",")]

    results = []
    for workers in worker_counts:
        result = drain(workers, args.jobs, content, args.latency)
        print(f"{workers} worker(s): {result['seconds']} s, {result['jobs_per_minute']} jobs/min, split {result['jobs_per_worker']}")
        results.append(result)

    base = results[0]["seconds"]
    for result in results:
        result["speedup"] = round(base / result["seconds"], 2)
        result["efficiency"] = round(result["speedup"] / (result["workers"] / results[0]["workers"]), 2)

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": git_commit(),
        "machine": f"{platform.system()} {platform.release()}, {os.cpu_count()} logical CPUs, Python {platform.python_version()}",
        "setup": {
            "jobs": args.jobs,
            "rows_per_catalogue": rows,
            "simulated_llm_latency_s_per_row": args.latency,
            "pipeline_row_concurrency": settings.pipeline_concurrency,
            "aws": "moto in-process (no network)",
            "workers_are": "threads in one process",
        },
        "caveats": [
            "LLM latency is SIMULATED (time.sleep), not measured from Gemini.",
            "The Gemini request quota is not modelled; on the free tier it caps throughput long before 8 workers.",
            "moto has no network latency, so real S3/SQS calls would add a little per job.",
        ],
        "results": results,
    }
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "scaling.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Queue-mode scaling benchmark",
        "",
        f"Generated {output['generated_at']} at commit `{output['commit']}` on {output['machine']}.",
        "",
        f"{args.jobs} catalogues × {rows} rows on one SQS queue, drained by N workers. Each row waits a **simulated** "
        f"{args.latency} s LLM call; rows inside one catalogue run {settings.pipeline_concurrency} at a time.",
        "",
        "| Workers | Wall time | Jobs / min | Speedup | Efficiency | Jobs per worker |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['workers']} | {r['seconds']} s | {r['jobs_per_minute']} | {r['speedup']}× | {round(r['efficiency'] * 100)}% | {r['jobs_per_worker']} |"
        )
    lines += ["", "**Caveats:**", *[f"- {c}" for c in output["caveats"]], "",
              "Re-run: `backend\\.venv\\Scripts\\python.exe scripts\\scaling_benchmark.py`", ""]
    (RESULTS_DIR / "scaling.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {RESULTS_DIR / 'scaling.json'} and scaling.md")


if __name__ == "__main__":
    main()
