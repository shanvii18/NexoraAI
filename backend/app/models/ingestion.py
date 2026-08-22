"""Pydantic schemas for supplier catalogue ingestion requests and responses."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class IngestionStatus(StrEnum):
    """Outcome of a catalogue upload and profile operation."""

    SUCCESS = "success"


class FileMetadata(BaseModel):
    """Basic metadata about the uploaded supplier file."""

    filename: str
    file_type: str
    size_bytes: int = Field(ge=0)


class ColumnInfo(BaseModel):
    """Profile information for a single column in the uploaded file."""

    name: str
    is_empty: bool


class IngestionProfile(BaseModel):
    """Structural profile of the parsed supplier catalogue."""

    rows: int = Field(ge=0)
    columns: int = Field(ge=0)
    column_names: list[str]
    column_details: list[ColumnInfo] = Field(default_factory=list)
    duplicate_rows: int = Field(ge=0)
    empty_columns: list[str] = Field(default_factory=list)
    preview: list[dict[str, Any]] = Field(default_factory=list)


class IngestionResponse(BaseModel):
    """Structured response returned after a successful catalogue upload."""

    status: IngestionStatus = IngestionStatus.SUCCESS
    file: FileMetadata
    profile: IngestionProfile
