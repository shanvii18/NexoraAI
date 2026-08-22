"""Pydantic schemas for deterministic supplier column mapping."""

from enum import StrEnum

from pydantic import BaseModel, Field


class MappingType(StrEnum):
    """How a supplier column was matched to a NEXORA product field."""

    EXACT = "EXACT"
    ALIAS = "ALIAS"
    UNMAPPED = "UNMAPPED"
    AMBIGUOUS = "AMBIGUOUS"


class ColumnMappingResult(BaseModel):
    """Mapping outcome for a single supplier column header."""

    source_column: str
    target_field: str | None = None
    mapping_type: MappingType
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str


class MapColumnsRequest(BaseModel):
    """Request body for column mapping."""

    columns: list[str] = Field(min_length=1)


class MapColumnsResponse(BaseModel):
    """Response containing mapping results for each supplier column."""

    mappings: list[ColumnMappingResult]
