"""
Validation script for event-driven ingestion (S3 -> SQS -> worker).

AWS is emulated in-process with moto (free, no Docker, no account), through
the same boto3 code that would talk to LocalStack or AWS.

Run from the backend directory:
    python tests/validate_cloud.py
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import sys
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Fake credentials for the emulator only; moto never contacts AWS.
for key, value in {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing", "AWS_DEFAULT_REGION": "us-east-1"}.items():
    os.environ.setdefault(key, value)

import boto3  # noqa: E402
from moto import mock_aws  # noqa: E402

from app.cloud.aws import CatalogueStore, JobQueue  # noqa: E402
from app.cloud.jobs import InMemoryJobStore, process_message, submit_job, worker_loop  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.models.product import AttributeStatus, Product, ProductAttribute  # noqa: E402
from app.services.pipeline import run_pipeline  # noqa: E402

SAMPLE = BACKEND_ROOT.parent / "public" / "samples" / "riverside_supply_catalogue.csv"


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


def fake_extractor(row: dict[str, Any], mappings: list[Any]) -> Product:
    product = Product()
    product.identity.manufacturer_part_number = str(row.get("Mfr Part #") or "") or None
    product.identity.brand_name = str(row.get("Brand Name") or "") or None
    product.identity.manufacturer_name = str(row.get("Manufacturer") or "") or None
    product.identity.product_name = str(row.get("Item Description") or "") or None
    product.attributes = [ProductAttribute(label="Voltage", raw_value=str(row.get("Voltage") or ""), status=AttributeStatus.EXTRACTED)]
    return product


def offline_run(content: bytes, filename: str) -> dict[str, Any]:
    result = asyncio.run(run_pipeline(content, filename, extractor=fake_extractor, persist=False))
    return {"total_rows": result.total_rows, "succeeded": result.succeeded, "skipped": result.skipped}


def make_infra(max_receive: int = 2) -> tuple[CatalogueStore, JobQueue, str]:
    """Same shape as infra/terraform: bucket, queue, and a DLQ via redrive policy."""
    s3 = boto3.client("s3", region_name="us-east-1")
    sqs = boto3.client("sqs", region_name="us-east-1")
    s3.create_bucket(Bucket="nexora-test")
    dlq_url = sqs.create_queue(QueueName="nexora-dlq")["QueueUrl"]
    dlq_arn = sqs.get_queue_attributes(QueueUrl=dlq_url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    url = sqs.create_queue(
        QueueName="nexora-ingestion",
        Attributes={
            "VisibilityTimeout": "60",
            "RedrivePolicy": json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": str(max_receive)}),
        },
    )["QueueUrl"]
    return CatalogueStore("nexora-test", s3), JobQueue(url, sqs), dlq_url


@mock_aws
def test_submit_and_process() -> None:
    store, queue, _ = make_infra()
    jobs = InMemoryJobStore()
    job = submit_job(SAMPLE.name, SAMPLE.read_bytes(), store, queue, jobs, submitted_by="r@x.co")
    check(job["status"] == "queued" and job["s3_key"].startswith(f"uploads/{job['job_id']}/"), "job recorded")
    check(store.get(job["s3_key"]) == SAMPLE.read_bytes(), "file stored in S3 byte for byte")
    check(queue.depth() == 1, "one message queued")
    message = queue.receive(wait_s=0)[0]
    check(message.body["job_id"] == job["job_id"], "message points at the job")
    outcome = process_message(message, store, queue, jobs, offline_run)
    done = jobs.get(job["job_id"])
    check(outcome == "done" and done["status"] == "done", "job done")
    check(done["result"] == {"total_rows": 14, "succeeded": 13, "skipped": 1}, f"pipeline ran: {done['result']}")
    check(queue.depth() == 0, "message deleted after success")
    print("PASS submit -> S3 + SQS -> worker -> done, message deleted")


@mock_aws
def test_retry_then_dead_letter() -> None:
    store, queue, dlq_url = make_infra(max_receive=2)
    jobs = InMemoryJobStore()
    job = submit_job("bad.csv", b"not,a\ncatalogue", store, queue, jobs)

    def broken(content: bytes, filename: str) -> dict[str, Any]:
        raise RuntimeError("Gemini unavailable")

    first = queue.receive(wait_s=0, visibility_s=0)[0]
    check(process_message(first, store, queue, jobs, broken) == "failed", "first attempt fails")
    check(jobs.get(job["job_id"])["status"] == "failed" and queue.depth() == 1, "failed message stays queued")
    second = queue.receive(wait_s=0, visibility_s=0)[0]
    check(second.receive_count == 2, "SQS redelivers with receive count 2")
    process_message(second, store, queue, jobs, broken)
    check(queue.receive(wait_s=0) == [], "after maxReceiveCount the main queue gives it up")
    dlq = boto3.client("sqs", region_name="us-east-1").receive_message(QueueUrl=dlq_url)
    check(len(dlq.get("Messages", [])) == 1, "message moved to the dead-letter queue")
    print("PASS failure -> redelivery -> dead-letter queue after 2 attempts")


@mock_aws
def test_duplicate_delivery_is_skipped() -> None:
    store, queue, _ = make_infra()
    jobs = InMemoryJobStore()
    job = submit_job(SAMPLE.name, SAMPLE.read_bytes(), store, queue, jobs)
    calls: list[str] = []

    def counting(content: bytes, filename: str) -> dict[str, Any]:
        calls.append(filename)
        return {"ok": True}

    process_message(queue.receive(wait_s=0)[0], store, queue, jobs, counting)
    queue.send({"job_id": job["job_id"], "s3_key": job["s3_key"], "filename": SAMPLE.name})  # at-least-once duplicate
    check(process_message(queue.receive(wait_s=0)[0], store, queue, jobs, counting) == "skipped", "duplicate skipped")
    check(len(calls) == 1 and queue.depth() == 0, "pipeline ran once; duplicate removed")
    print("PASS idempotent: duplicate SQS delivery processed once")


@mock_aws
def test_worker_loop_drains_queue() -> None:
    store, queue, _ = make_infra()
    jobs = InMemoryJobStore()
    ids = [submit_job(f"cat{i}.csv", SAMPLE.read_bytes(), store, queue, jobs)["job_id"] for i in range(3)]
    counts = worker_loop(store, queue, jobs, offline_run, wait_s=0, idle_exit_after=1)
    check(counts == {"done": 3, "skipped": 0, "failed": 0}, f"worker counts {counts}")
    check(all(jobs.get(i)["status"] == "done" for i in ids), "all jobs done")
    print("PASS worker loop drains the queue")


def test_api_queue_mode() -> None:
    from pymongo import MongoClient

    try:
        MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500).admin.command("ping")
    except Exception:  # noqa: BLE001
        print("SKIP API queue checks (MongoDB not reachable)")
        return
    from fastapi.testclient import TestClient

    from app.api.routes import jobs as jobs_route
    from app.main import app

    saved = (settings.queue_enabled, settings.mongodb_database, settings.s3_bucket, settings.sqs_queue_name)
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="nexora-api-test")
        boto3.client("sqs", region_name="us-east-1").create_queue(QueueName="nexora-api-test")
        settings.queue_enabled, settings.mongodb_database = True, "nexora_cloud_test"
        settings.s3_bucket, settings.sqs_queue_name = "nexora-api-test", "nexora-api-test"
        jobs_route._backends.cache_clear()
        try:
            with TestClient(app) as client:
                files = {"file": (SAMPLE.name, io.BytesIO(SAMPLE.read_bytes()), "text/csv")}
                response = client.post("/api/jobs", files=files)
                check(response.status_code == 202 and response.json()["status"] == "queued", f"202 queued: {response.text[:200]}")
                job_id = response.json()["job_id"]
                check(client.get(f"/api/jobs/{job_id}").json()["status"] == "queued", "status endpoint")
                check(client.get("/api/jobs/nope").status_code == 404, "unknown job 404")
                bad = client.post("/api/jobs", files={"file": ("x.exe", io.BytesIO(b"MZ"), "application/octet-stream")})
                check(bad.status_code in (400, 415, 422), f"bad extension rejected ({bad.status_code})")
                store, queue, job_store = jobs_route._backends()
                check(process_message(queue.receive(wait_s=0)[0], store, queue, job_store, offline_run) == "done", "worker finishes API job")
                check(client.get(f"/api/jobs/{job_id}").json()["status"] == "done", "status becomes done")
            settings.queue_enabled = False
            with TestClient(app) as client:
                check(client.get("/api/jobs/x").status_code == 404, "queue mode off -> 404")
            print("PASS API: POST /api/jobs 202 -> worker -> GET shows done; off by default")
        finally:
            settings.queue_enabled, settings.mongodb_database, settings.s3_bucket, settings.sqs_queue_name = saved
            jobs_route._backends.cache_clear()
            MongoClient(settings.mongodb_uri).drop_database("nexora_cloud_test")


def main() -> None:
    test_submit_and_process()
    test_retry_then_dead_letter()
    test_duplicate_delivery_is_skipped()
    test_worker_loop_drains_queue()
    test_api_queue_mode()
    print("All cloud validation checks passed.")


if __name__ == "__main__":
    main()
