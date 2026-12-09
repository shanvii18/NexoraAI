"""Pipeline run, product, review, stats and export endpoints."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from app.api.deps import require_role
from app.core.rate_limit import rate_limit
from app.models.product import ReviewAction, StoredProduct, ValidationStatus
from app.models.user import Role, UserPublic
from app.services import repository
from app.services.delivery import products_to_delivery_csv
from app.services.ingestion import IngestionError
from app.services.gemini import extract_product
from app.services.pipeline import PipelineResult, RowExtractor, run_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["pipeline"])

DB_UNAVAILABLE = "Database unavailable. Start MongoDB (or set MONGODB_URI) and retry."


def get_row_extractor() -> RowExtractor:
    """
    Dependency that supplies the row extractor (live Gemini by default).

    Tests swap it with ``app.dependency_overrides[get_row_extractor]`` to run
    the whole API offline — no monkey-patching needed.
    """
    return extract_product


@router.post(
    "/pipeline/run",
    response_model=PipelineResult,
    dependencies=[
        Depends(require_role(Role.REVIEWER)),
        Depends(rate_limit("runs", "rate_limit_runs_per_hour", 3600)),
    ],
)
async def run_enrichment_pipeline(
    file: UploadFile = File(..., description="Supplier catalogue CSV or XLSX"),
    persist: bool = Query(True, description="Persist extracted products to MongoDB"),
    extractor: RowExtractor = Depends(get_row_extractor),
) -> PipelineResult | JSONResponse:
    """
    Run ingest -> map -> extract -> normalize -> validate -> store -> deliver
    over an uploaded catalogue. Per-row failures are reported in ``rows``; they
    never become fake successes.
    """
    content = await file.read()
    try:
        return await run_pipeline(
            content=content,
            filename=file.filename or "upload.csv",
            extractor=extractor,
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
    limit: int = Query(100, ge=1, le=500),
    skip: int = Query(0, ge=0),
    validation_status: ValidationStatus | None = Query(None),
    run_id: str | None = Query(None),
    q: str | None = Query(None, max_length=100, description="Search name, MPN, brand"),
) -> list[StoredProduct]:
    """List stored products (newest first). Returns an empty list when the DB is down."""
    try:
        return await repository.list_products(
            limit=limit,
            skip=skip,
            validation_status=validation_status.value if validation_status else None,
            run_id=run_id,
            search=q,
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


class ReviewRequest(BaseModel):
    """A reviewer's decision on a flagged product."""

    action: ReviewAction
    note: str | None = Field(default=None, max_length=500)
    corrections: dict[str, str] = Field(
        default_factory=dict,
        description="Identity fields to correct, e.g. {'manufacturer_name': 'Volta Motors Ltd'}",
    )


@router.post("/products/{product_id}/review", response_model=StoredProduct)
async def review_product(
    product_id: str,
    request: ReviewRequest,
    user: UserPublic | None = Depends(require_role(Role.REVIEWER)),
) -> StoredProduct:
    """Approve (-> VALID) or reject (-> INVALID) a product, with an audit record."""
    try:
        product = await repository.review_product(
            product_id,
            request.action,
            request.note,
            request.corrections,
            reviewed_by=user.email if user else None,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("review_product failed: %s", exc)
        raise HTTPException(status_code=503, detail=DB_UNAVAILABLE) from exc
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.get("/stats")
async def get_stats() -> dict[str, Any]:
    """Dashboard metrics computed from stored products."""
    try:
        stats = await repository.compute_stats()
        stats["recent_runs"] = await repository.list_runs(limit=10)
        return stats
    except Exception as exc:  # noqa: BLE001
        logger.warning("get_stats failed: %s", exc)
        raise HTTPException(status_code=503, detail=DB_UNAVAILABLE) from exc


@router.get("/runs")
async def list_runs(limit: int = Query(20, ge=1, le=100)) -> list[dict[str, Any]]:
    """Recent pipeline runs, newest first."""
    try:
        return await repository.list_runs(limit=limit)
    except Exception as exc:  # noqa: BLE001
        logger.warning("list_runs failed: %s", exc)
        return []


ExportFilter = Literal["all", "approved", "needs_review"]

_EXPORT_STATUSES: dict[str, set[str] | None] = {
    "all": None,
    "approved": {ValidationStatus.VALID.value},
    "needs_review": {ValidationStatus.NEEDS_REVIEW.value, ValidationStatus.WARNING.value},
}


@router.get("/export/delivery")
async def export_delivery(
    status: ExportFilter = Query("all", description="all | approved | needs_review"),
    format: Literal["csv", "json"] = Query("csv"),  # noqa: A002 — public API name
) -> Response:
    """
    Export stored products as delivery-format CSV or full JSON.

    If nothing matches (or the database is unavailable) a header-only CSV / an
    empty JSON list is returned, so consumers always get a valid file.
    """
    try:
        products = await repository.list_products(limit=5000, skip=0)
    except Exception as exc:  # noqa: BLE001
        logger.warning("export_delivery could not read products: %s", exc)
        products = []

    allowed = _EXPORT_STATUSES[status]
    if allowed is not None:
        products = [
            p
            for p in products
            if p.quality.validation_status and p.quality.validation_status.value in allowed
        ]

    if format == "json":
        payload = [p.model_dump(mode="json", by_alias=True) for p in products]
        return Response(
            content=json.dumps(payload, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="nexora_{status}.json"'},
        )
    return PlainTextResponse(
        content=products_to_delivery_csv(list(products)),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="nexora_{status}.csv"'},
    )
