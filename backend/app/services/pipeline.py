"""
End-to-end enrichment pipeline.

Connects the existing building blocks:

    CSV/XLSX bytes
      -> ingestion (validate type/size, preserve original rows)
      -> column mapping (deterministic)
      -> Gemini extraction (per row, in a worker thread, bounded concurrency)
      -> unit normalization (deterministic rules)
      -> validation / quality scoring
      -> MongoDB persistence (best-effort, never blocks success)
      -> delivery-format CSV

Failures are captured per row and never converted into fake successes.

Design note: ``run_pipeline`` is ``async`` so it can be awaited directly from a
FastAPI route. The Gemini SDK call is blocking, so each row's extractor runs
in ``asyncio.to_thread`` to keep the event loop free for other requests, and
up to ``PIPELINE_CONCURRENCY`` rows are extracted at the same time.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import settings
from app.models.mapping import ColumnMappingResult
from app.models.product import Product, StoredProduct
from app.services.column_mapper import map_columns
from app.services.delivery import products_to_delivery_csv
from app.services.gemini import extract_product
from app.services.ingestion import (
    IngestionError,
    read_catalogue_file,
    sanitize_filename,
    validate_extension,
    validate_file_size,
)
from app.services.normalizer import normalize_product
from app.services.vocabulary import apply_brand_aliases
from app.services.validation import enforce_identity_provenance, validate_product

logger = logging.getLogger(__name__)

def repository_new_id() -> str:
    """New run id (kept here so runs get ids even when MongoDB is down)."""
    return uuid.uuid4().hex


RowExtractor = Callable[[dict[str, Any], list[ColumnMappingResult]], Product]
# Called with (source_row, raw extractor output, final product) for every row
# that succeeds. Used by the evaluation script; the API does not set it.
ProductHook = Callable[[int, Product, Product], None]


class PipelineRowStatus:
    """String constants for per-row outcomes."""

    SUCCESS = "success"
    ERROR = "error"
    SKIPPED = "skipped"  # exact duplicate of an earlier row: no LLM call, no product


class PipelineRowResult(BaseModel):
    """Outcome of processing a single supplier row."""

    row_index: int
    status: str
    product_id: str | None = None
    validation_status: str | None = None
    persisted: bool = False
    error: str | None = None


class PipelineResult(BaseModel):
    """Aggregated outcome of a full catalogue run."""

    run_id: str | None = None
    filename: str
    total_rows: int
    succeeded: int
    failed: int
    skipped: int = 0
    delivery_csv: str
    rows: list[PipelineRowResult] = Field(default_factory=list)
    product_count: int = 0
    persisted_count: int = 0
    persistence_error: str | None = None
    status_counts: dict[str, int] = Field(default_factory=dict)
    duration_s: float | None = None


def _row_to_dict(row: Any) -> dict[str, Any]:
    """Convert a pandas Series row into a plain JSON-safe dict (NaN -> None)."""
    return {
        str(key): (
            None if value is None or (isinstance(value, float) and value != value) else value
        )
        for key, value in row.items()
    }


async def _prepare_persistence() -> str | None:
    """
    Check MongoDB once per run and create indexes.

    Returns ``None`` when the database is usable, otherwise a short reason.
    Checking once avoids waiting for a server-selection timeout on every row
    when the database is down.
    """
    from app.core.database import ping_database
    from app.services import repository  # local import avoids cycle at module load

    ok, error = await ping_database()
    if not ok:
        # Full driver error goes to the server log only; clients get a short reason.
        logger.warning("MongoDB ping failed: %s", error)
        return "Database unavailable — products were processed but not saved."
    try:
        await repository.ensure_indexes()
    except Exception as exc:  # noqa: BLE001 — indexes are best-effort
        logger.warning("Could not ensure product indexes: %s", exc)
    return None


async def run_pipeline(
    content: bytes,
    filename: str,
    extractor: RowExtractor = extract_product,
    persist: bool = True,
    concurrency: int | None = None,
    on_product: ProductHook | None = None,
) -> PipelineResult:
    """
    Run the full enrichment pipeline over an uploaded catalogue.

    Args:
        content: Raw file bytes (CSV or XLSX).
        filename: Original file name; its extension selects the parser.
        extractor: Row -> Product function. Defaults to the live Gemini
            extractor; tests and benchmarks pass an offline stand-in.
        persist: When True, store each product in MongoDB (if reachable).
        concurrency: Max rows extracted at once (default: PIPELINE_CONCURRENCY).
        on_product: Optional hook receiving (source_row, raw extractor output,
            final product); the evaluation script scores both against gold labels.

    Raises:
        IngestionError: The file type, size, or contents are invalid.
    """
    started_at = datetime.now(timezone.utc)
    clock = time.perf_counter()
    run_id = repository_new_id()

    safe_filename = sanitize_filename(filename)
    file_type = validate_extension(safe_filename)
    validate_file_size(len(content))
    dataframe = read_catalogue_file(content, file_type)
    if len(dataframe) > settings.max_rows_per_run:
        raise IngestionError(
            f"This catalogue has {len(dataframe)} rows; the limit per run is "
            f"{settings.max_rows_per_run}. Split the file and upload the parts.",
            status_code=413,
        )

    mappings = map_columns([str(column) for column in dataframe.columns])

    persistence_error: str | None = None
    if persist:
        persistence_error = await _prepare_persistence()
        if persistence_error:
            logger.warning("Persistence disabled for this run: %s", persistence_error)

    from app.services import repository

    can_persist = persist and persistence_error is None
    # Reviewer-approved brand aliases (controlled vocabulary); none without a database.
    brand_aliases: dict[str, str] = {}
    if can_persist:
        try:
            from app.services.vocabulary_store import load_brand_aliases

            brand_aliases = await load_brand_aliases()
        except Exception as exc:  # noqa: BLE001 — vocabulary is optional, never fail the run
            logger.warning("Brand vocabulary not loaded: %s", exc)
    semaphore = asyncio.Semaphore(max(1, concurrency or settings.pipeline_concurrency))

    # Exact duplicate rows are skipped: they would cost an LLM call and create
    # a second copy of the same product.
    duplicate_mask = dataframe.duplicated(keep="first").tolist()

    async def process_row(position: int, raw_row: Any) -> tuple[PipelineRowResult, Product | None]:
        """Extract -> normalize -> validate -> (persist) one row. Never raises."""
        source_row = position + 2  # +1 for 1-based rows, +1 for the header row
        row = _row_to_dict(raw_row)
        row_result = PipelineRowResult(row_index=source_row, status=PipelineRowStatus.SUCCESS)
        if duplicate_mask[position]:
            row_result.status = PipelineRowStatus.SKIPPED
            row_result.error = "Exact duplicate of an earlier row — skipped"
            return row_result, None
        try:
            async with semaphore:  # bound concurrent LLM calls (free-tier rate limits)
                product = await asyncio.to_thread(extractor, row, mappings)
            raw_product = product.model_copy(deep=True) if on_product is not None else None
            enforce_identity_provenance(product, row, mappings)
            product = validate_product(normalize_product(product))
            if brand_aliases:
                apply_brand_aliases(product, brand_aliases)
            product.source.source_file = safe_filename
            product.source.source_row = source_row
            product.source.source_type = file_type
            product.source.processed_at = datetime.now(timezone.utc)

            if can_persist:
                try:
                    stored = StoredProduct.from_product(
                        product,
                        repository.new_id(),
                        raw_source=row,
                        run_id=run_id,
                        ingested_at=datetime.now(timezone.utc),
                    )
                    await repository.save_stored_product(stored)
                    product = stored
                    row_result.product_id = stored.product_id
                    row_result.persisted = True
                except Exception as exc:  # noqa: BLE001 — DB failure must not fail the row
                    logger.warning("Row %s not persisted: %s", source_row, exc)

            if on_product is not None and raw_product is not None:
                on_product(source_row, raw_product, product)
            status = product.quality.validation_status
            row_result.validation_status = status.value if status else None
            return row_result, product
        except Exception as exc:  # noqa: BLE001 — record the failure, never fake success
            row_result.status = PipelineRowStatus.ERROR
            row_result.error = str(exc) or exc.__class__.__name__
            logger.info("Row %s failed: %s", source_row, row_result.error)
            return row_result, None

    outcomes = await asyncio.gather(
        *(process_row(position, raw) for position, (_, raw) in enumerate(dataframe.iterrows()))
    )  # gather preserves input order, so rows stay in source order
    row_results = [result for result, _ in outcomes]
    products = [product for _, product in outcomes if product is not None]

    succeeded = sum(1 for r in row_results if r.status == PipelineRowStatus.SUCCESS)
    skipped = sum(1 for r in row_results if r.status == PipelineRowStatus.SKIPPED)
    status_counts: dict[str, int] = {}
    for r in row_results:
        if r.validation_status:
            status_counts[r.validation_status] = status_counts.get(r.validation_status, 0) + 1

    result = PipelineResult(
        run_id=run_id,
        filename=safe_filename,
        total_rows=len(dataframe),
        succeeded=succeeded,
        failed=len(row_results) - succeeded - skipped,
        skipped=skipped,
        delivery_csv=products_to_delivery_csv(products),
        rows=row_results,
        product_count=len(products),
        persisted_count=sum(1 for r in row_results if r.persisted),
        persistence_error=persistence_error if persist else None,
        status_counts=status_counts,
        duration_s=round(time.perf_counter() - clock, 2),
    )

    if can_persist:
        try:
            await repository.save_run(
                {
                    "run_id": run_id,
                    "filename": safe_filename,
                    "started_at": started_at,
                    "duration_s": result.duration_s,
                    "total_rows": result.total_rows,
                    "succeeded": result.succeeded,
                    "failed": result.failed,
                    "skipped": result.skipped,
                    "status_counts": status_counts,
                }
            )
        except Exception as exc:  # noqa: BLE001 — the run summary is best-effort
            logger.warning("Run summary not saved: %s", exc)

    return result
