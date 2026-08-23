"""
End-to-end enrichment pipeline.

Connects the existing building blocks:

    CSV bytes
      -> ingestion (preserve original rows)
      -> column mapping (deterministic)
      -> Gemini extraction (per row)
      -> validation / quality scoring
      -> MongoDB persistence (best-effort, never blocks success)
      -> delivery-format CSV

Failures are captured per row and never converted into fake successes.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Callable

from pydantic import BaseModel, Field

from app.models.mapping import ColumnMappingResult, MappingType
from app.models.product import Product
from app.services.column_mapper import map_columns
from app.services.delivery import products_to_delivery_csv
from app.services.gemini import extract_product
from app.services.ingestion import read_csv
from app.services.validation import validate_product

RowExtractor = Callable[[dict[str, Any], list[ColumnMappingResult]], Product]


class PipelineRowStatus:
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


def _row_to_dict(row: Any) -> dict[str, Any]:
    """Convert a pandas Series row into a plain JSON-safe dict."""
    return {
        str(key): (
            None
            if value is None or (isinstance(value, float) and value != value)
            else value
        )
        for key, value in row.items()
    }


def run_pipeline(
    content: bytes,
    filename: str,
    extractor: RowExtractor = extract_product,
    persist: bool = True,
) -> PipelineResult:
    """
    Run the full enrichment pipeline over CSV ``content``.

    ``extractor`` defaults to the live Gemini extractor but can be replaced
    for offline testing. ``persist`` controls MongoDB writes; when False the
    pipeline still produces a delivery CSV (useful for local validation).
    """
    dataframe = read_csv(content)
    column_names = [str(column) for column in dataframe.columns]
    mappings = map_columns(column_names)

    from app.services import repository  # local import avoids cycle at module load

    loop = asyncio.new_event_loop()
    try:
        if persist:
            try:
                loop.run_until_complete(repository.ensure_product_indexes())
            except Exception:  # noqa: BLE001 — indexes are best-effort
                pass

        successful_products: list[Product] = []
        row_results: list[PipelineRowResult] = []
        succeeded = 0
        failed = 0

        for index, raw_row in dataframe.iterrows():
            row = _row_to_dict(raw_row)
            row_result = PipelineRowResult(
                row_index=int(index) + 2, status=PipelineRowStatus.SUCCESS
            )

            try:
                product = extractor(row, mappings)
                product = validate_product(product)

                product.source.source_file = filename
                product.source.source_row = int(index) + 2
                product.source.source_type = "csv"
                product.source.processed_at = datetime.now(timezone.utc)

                persisted = False
                if persist:
                    try:
                        pid = loop.run_until_complete(repository.save_product(product))
                        product.product_id = pid  # type: ignore[attr-defined]
                        row_result.product_id = pid
                        persisted = True
                    except Exception:  # noqa: BLE001 — DB down must not fail the row
                        persisted = False

                row_result.persisted = persisted
                row_result.validation_status = (
                    product.quality.validation_status.value
                    if product.quality.validation_status
                    else None
                )
                successful_products.append(product)
                succeeded += 1
            except Exception as exc:  # noqa: BLE001 — record, never fake success
                row_result.status = PipelineRowStatus.ERROR
                row_result.error = str(exc) or exc.__class__.__name__
                failed += 1

            row_results.append(row_result)

        delivery_csv = products_to_delivery_csv(successful_products)
    finally:
        loop.close()

    return PipelineResult(
        filename=filename,
        total_rows=len(dataframe),
        succeeded=succeeded,
        failed=failed,
        delivery_csv=delivery_csv,
        rows=row_results,
        product_count=len(successful_products),
    )
