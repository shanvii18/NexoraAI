"""
End-to-end enrichment pipeline.

Connects the existing building blocks:

    CSV/XLSX bytes
      -> ingestion (validate type/size, preserve original rows)
      -> column mapping (deterministic)
      -> Gemini extraction (per row, in a worker thread)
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
    read_catalogue_file,
    sanitize_filename,
    validate_extension,
    validate_file_size,
)
from app.services.validation import validate_product

logger = logging.getLogger(__name__)

RowExtractor = Callable[[dict[str, Any], list[ColumnMappingResult]], Product]


class PipelineRowStatus:
    """String constants for per-row outcomes."""

    SUCCESS = "success"
    ERROR = "error"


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

    filename: str
    total_rows: int
    succeeded: int
    failed: int
    delivery_csv: str
    rows: list[PipelineRowResult] = Field(default_factory=list)
    product_count: int = 0
    persisted_count: int = 0
    persistence_error: str | None = None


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
        await repository.ensure_product_indexes()
    except Exception as exc:  # noqa: BLE001 — indexes are best-effort
        logger.warning("Could not ensure product indexes: %s", exc)
    return None


async def run_pipeline(
    content: bytes,
    filename: str,
    extractor: RowExtractor = extract_product,
    persist: bool = True,
    concurrency: int | None = None,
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

    Raises:
        IngestionError: The file type, size, or contents are invalid.
    """
    safe_filename = sanitize_filename(filename)
    file_type = validate_extension(safe_filename)
    validate_file_size(len(content))
    dataframe = read_catalogue_file(content, file_type)

    mappings = map_columns([str(column) for column in dataframe.columns])

    persistence_error: str | None = None
    if persist:
        persistence_error = await _prepare_persistence()
        if persistence_error:
            logger.warning("Persistence disabled for this run: %s", persistence_error)

    from app.services import repository

    can_persist = persist and persistence_error is None
    semaphore = asyncio.Semaphore(max(1, concurrency or settings.pipeline_concurrency))

    async def process_row(position: int, raw_row: Any) -> tuple[PipelineRowResult, Product | None]:
        """Extract, validate and (optionally) persist one row. Never raises."""
        source_row = position + 2  # +1 for 1-based rows, +1 for the header row
        row_result = PipelineRowResult(row_index=source_row, status=PipelineRowStatus.SUCCESS)
        try:
            async with semaphore:  # bound concurrent LLM calls (free-tier rate limits)
                product = await asyncio.to_thread(extractor, _row_to_dict(raw_row), mappings)
            product = validate_product(product)
            product.source.source_file = safe_filename
            product.source.source_row = source_row
            product.source.source_type = file_type
            product.source.processed_at = datetime.now(timezone.utc)

            if can_persist:
                try:
                    product_id = await repository.save_product(product)
                    product = StoredProduct.from_product(product, product_id)
                    row_result.product_id = product_id
                    row_result.persisted = True
                except Exception as exc:  # noqa: BLE001 — DB failure must not fail the row
                    logger.warning("Row %s not persisted: %s", source_row, exc)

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
    return PipelineResult(
        filename=safe_filename,
        total_rows=len(dataframe),
        succeeded=succeeded,
        failed=len(row_results) - succeeded,
        delivery_csv=products_to_delivery_csv(products),
        rows=row_results,
        product_count=len(products),
        persisted_count=sum(1 for r in row_results if r.persisted),
        persistence_error=persistence_error if persist else None,
    )
