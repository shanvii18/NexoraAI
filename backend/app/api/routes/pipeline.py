"""End-to-end pipeline, product retrieval, and delivery export endpoints."""

import io

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse

from app.core.database import ping_database
from app.models.product import Product
from app.services import repository
from app.services.delivery import DELIVERY_COLUMNS, products_to_delivery_csv
from app.services.pipeline import PipelineResult, run_pipeline

router = APIRouter(prefix="/api", tags=["pipeline"])


@router.post("/pipeline/run", response_model=PipelineResult)
async def run_enrichment_pipeline(
    file: UploadFile = File(..., description="Supplier catalogue CSV"),
    persist: bool = Query(True, description="Persist extracted products to MongoDB"),
) -> PipelineResult:
    """
    Run the full ingestion → mapping → extraction → validation → delivery
    pipeline over an uploaded CSV. Failures are reported per row; they never
    become fake successes.
    """
    content = await file.read()
    try:
        return run_pipeline(
            content=content,
            filename=file.filename or "upload.csv",
            persist=persist,
        )
    except Exception as exc:  # noqa: BLE001 — surface a clear 400 for bad input
        raise HTTPException(status_code=400, detail=str(exc) or exc.__class__.__name__) from exc


@router.get("/products", response_model=list[Product])
async def list_products(
    limit: int = Query(50, ge=1, le=500),
    skip: int = Query(0, ge=0),
    validation_status: str | None = Query(None),
) -> list[Product]:
    """List stored products (newest first). Degrades to empty when DB is down."""
    try:
        return await repository.list_products(
            limit=limit, skip=skip, validation_status=validation_status
        )
    except Exception:  # noqa: BLE001 — keep the app usable without a database
        return []


@router.get("/products/{product_id}", response_model=Product)
async def get_product(product_id: str) -> Product:
    """Return a single stored product, or 404 if not found / DB unavailable."""
    try:
        product = await repository.get_product(product_id)
    except Exception:  # noqa: BLE001
        product = None
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.get("/export/delivery")
async def export_delivery_csv() -> PlainTextResponse:
    """
    Return the delivery-format CSV for all stored products.

    If no products are stored (or the database is unavailable) an empty CSV
    with the correct headers is returned so downstream consumers get a valid
    file every time.
    """
    try:
        products = await repository.list_products(limit=1000, skip=0)
    except Exception:  # noqa: BLE001
        products = []

    csv_text = products_to_delivery_csv(products) if products else _empty_delivery_csv()
    return PlainTextResponse(content=csv_text, media_type="text/csv")


def _empty_delivery_csv() -> str:
    buffer = io.StringIO()
    import csv

    writer = csv.DictWriter(buffer, fieldnames=DELIVERY_COLUMNS)
    writer.writeheader()
    return buffer.getvalue()
