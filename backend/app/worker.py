"""
Queue worker: run with ``python -m app.worker`` (from backend/).

Long-polls SQS, downloads each catalogue from S3, runs the same pipeline as
the API (Gemini extraction, rules, MongoDB), and records the job result.
Start several copies to scale out; they share the queue. Stop with Ctrl+C.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import threading
from typing import Any

from app.cloud.aws import CatalogueStore, JobQueue
from app.cloud.jobs import MongoJobStore, worker_loop
from app.core.config import settings
from app.core.database import close_mongo_connection, connect_to_mongo
from app.services.gemini import extract_product
from app.services.pipeline import run_pipeline

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("nexora.worker")


class PipelineRunner:
    """
    Runs pipelines on ONE event loop for the worker's lifetime: the async
    MongoDB client is bound to the loop it was created on, so a fresh
    asyncio.run() per job would break persistence.
    """

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self.loop.run_until_complete(connect_to_mongo())

    def __call__(self, content: bytes, filename: str) -> dict[str, Any]:
        result = self.loop.run_until_complete(
            run_pipeline(content, filename, extractor=extract_product, persist=True)
        )
        return {
            "run_id": result.run_id,
            "total_rows": result.total_rows,
            "succeeded": result.succeeded,
            "failed": result.failed,
            "skipped": result.skipped,
            "status_counts": result.status_counts,
        }

    def close(self) -> None:
        self.loop.run_until_complete(close_mongo_connection())
        self.loop.close()


def main() -> None:
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    runner = PipelineRunner()
    store, queue = CatalogueStore(), JobQueue()
    jobs = MongoJobStore(settings.mongodb_uri, settings.mongodb_database)
    logger.info("Worker polling %s (bucket %s)", queue.url, store.bucket)
    try:
        counts = worker_loop(store, queue, jobs, runner, stop=stop)
    finally:
        runner.close()
    logger.info("Worker stopped: %s", counts)


if __name__ == "__main__":
    main()
