"""Gemini-powered product extraction endpoints."""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from app.api.deps import require_role
from app.core.rate_limit import rate_limit
from app.models.mapping import ColumnMappingResult
from app.models.product import Product
from app.models.user import Role
from app.services.gemini import ExtractionError, extract_product

router = APIRouter(prefix="/api/extraction", tags=["extraction"])


class ExtractProductRequest(BaseModel):
    """Request body for single-row product extraction."""

    row: dict[str, Any]
    mappings: list[ColumnMappingResult] = Field(default_factory=list)


@router.post(
    "/product",
    response_model=Product,
    dependencies=[
        Depends(require_role(Role.REVIEWER)),
        Depends(rate_limit("extract", "rate_limit_ask_per_minute", 60)),
    ],
)
async def extract_product_from_row(
    request: ExtractProductRequest,
) -> Product | JSONResponse:
    """Extract a normalized Product from one supplier row using Gemini."""
    try:
        return await asyncio.to_thread(extract_product, request.row, request.mappings)
    except ExtractionError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"status": "error", "detail": exc.message},
        )
    except ValidationError:
        return JSONResponse(
            status_code=422,
            content={
                "status": "error",
                "detail": "Extracted product failed Pydantic validation.",
            },
        )
    except Exception:  # noqa: BLE001
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "detail": "An unexpected error occurred during product extraction.",
            },
        )
