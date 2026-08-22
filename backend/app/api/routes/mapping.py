"""Deterministic supplier column mapping endpoints."""

from fastapi import APIRouter

from app.models.mapping import MapColumnsRequest, MapColumnsResponse
from app.services.column_mapper import map_columns

router = APIRouter(prefix="/api/ingestion", tags=["mapping"])


@router.post("/map-columns", response_model=MapColumnsResponse)
async def map_supplier_columns(request: MapColumnsRequest) -> MapColumnsResponse:
    """
    Map raw supplier column headers to normalized NEXORA Product fields.

    Uses deterministic exact matches and curated aliases only.
    """
    return MapColumnsResponse(mappings=map_columns(request.columns))
