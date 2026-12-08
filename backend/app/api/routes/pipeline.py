"""End-to-end pipeline, product retrieval, and delivery export endpoints."""

from __future__ import annotations

import logging

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse

from app.models.product import StoredProduct
from app.services import repository
from app.services.delivery import products_to_delivery_csv
from app.services.ingestion import IngestionError
from app.services.pipeline import PipelineResult, run_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["pipeline"])


@router.post("/pipeline/run", response_model=PipelineResult)
async def run_enrichment_pipeline(
    file: UploadFile = File(..., description="Supplier catalogue CSV or XLSX"),
    persist: bool = Query(True, description="Persist extracted products to MongoDB"),
) -> PipelineResult | JSONResponse:
    """
    Run ingestion -> mapping -> extraction -> validation -> delivery over an
    uploaded catalogue. Per-row failures are reported in ``rows``; they never
    become fake successes.
    """
    content = await file.read()
    try:
        return await run_pipeline(
            content=content,
            filename=file.filename or "upload.csv",
            persist=persist,
        )
    except IngestionError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"status": "error", "detail": exc.message},
        )
    except Exception:  # noqa: BLE001 — never leak stack traces to clients
        logger.exception("Pipeline run failed")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "detail": "Unexpected error while running the pipeline."},
        )


@router.get("/products", response_model=list[StoredProduct])
async def list_products(
    limit: int = Query(50, ge=1, le=500),
    skip: int = Query(0, ge=0),
    validation_status: str | None = Query(None),
) -> list[StoredProduct]:
    """List stored products (newest first). Returns an empty list when the DB is down."""
    try:
        return await repository.list_products(
            limit=limit, skip=skip, validation_status=validation_status
        )
    except Exception as exc:  # noqa: BLE001 — keep the app usable without a database
        logger.warning("list_products failed: %s", exc)
        return []


@router.get("/products/{product_id}", response_model=StoredProduct)
async def get_product(product_id: str) -> StoredProduct:
    """Return a single stored product, or 404 if not found / DB unavailable."""
    try:
        product = await repository.get_product(product_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("get_product failed: %s", exc)
        product = None
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.get("/export/delivery")
async def export_delivery_csv() -> PlainTextResponse:
    """
    Return the delivery-format CSV for stored products.

    If nothing is stored (or the database is unavailable) a header-only CSV is
    returned so downstream consumers always get a valid file.
    """
    try:
        products = await repository.list_products(limit=1000, skip=0)
    except Exception as exc:  # noqa: BLE001
        logger.warning("export_delivery_csv could not read products: %s", exc)
        products = []

    return PlainTextResponse(
        content=products_to_delivery_csv(list(products)),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="nexora_delivery.csv"'},
    )
