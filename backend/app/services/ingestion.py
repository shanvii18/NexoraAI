"""
Supplier catalogue ingestion service.

Reads CSV/XLSX uploads in memory, validates them, profiles structure,
and returns a preview — without persisting files or running AI extraction.
"""

from __future__ import annotations

import io
import math
import re
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.config import settings
from app.models.ingestion import (
    ColumnInfo,
    FileMetadata,
    IngestionProfile,
    IngestionResponse,
    IngestionStatus,
)

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".csv", ".xlsx"})


class IngestionError(Exception):
    """Raised when an uploaded catalogue fails validation or parsing."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def sanitize_filename(filename: str | None) -> str:
    """
    Return a safe basename for logging/response metadata.

    Strips directory components and replaces unsafe characters.
    """
    if not filename:
        return "upload"

    basename = Path(filename).name
    safe_name = re.sub(r"[^\w.\- ]", "_", basename).strip()
    return safe_name or "upload"


def validate_extension(filename: str) -> str:
    """
    Validate the file extension and return the normalized file type.

    Returns:
        Lowercase extension without the dot, e.g. ``"csv"`` or ``"xlsx"``.

    Raises:
        IngestionError: If the extension is unsupported.
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(ext.lstrip(".") for ext in SUPPORTED_EXTENSIONS))
        raise IngestionError(
            f"Unsupported file type '{suffix or 'unknown'}'. Supported types: {allowed}.",
            status_code=415,
        )
    return suffix.lstrip(".")


def validate_file_size(size_bytes: int) -> None:
    """Reject files that are empty or exceed the configured upload limit."""
    if size_bytes <= 0:
        raise IngestionError("Uploaded file is empty.", status_code=400)

    if size_bytes > settings.max_upload_size_bytes:
        limit_mb = settings.max_upload_size_bytes // (1024 * 1024)
        raise IngestionError(
            f"File exceeds the maximum allowed size of {limit_mb} MB.",
            status_code=413,
        )


def read_csv(content: bytes) -> pd.DataFrame:
    """Parse CSV bytes into a pandas DataFrame."""
    buffer = io.BytesIO(content)
    try:
        return pd.read_csv(buffer, dtype=str, keep_default_na=True)
    except pd.errors.EmptyDataError as exc:
        raise IngestionError("CSV file contains no readable data.", status_code=400) from exc
    except Exception as exc:  # noqa: BLE001
        raise IngestionError(
            "Unable to parse CSV file. Check that the file is valid UTF-8 CSV.",
            status_code=422,
        ) from exc


def read_xlsx(content: bytes) -> pd.DataFrame:
    """Parse XLSX bytes into a pandas DataFrame."""
    buffer = io.BytesIO(content)
    try:
        return pd.read_excel(buffer, engine="openpyxl", dtype=str)
    except ValueError as exc:
        raise IngestionError(
            "Unable to parse XLSX file. Check that the workbook is valid.",
            status_code=422,
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise IngestionError(
            "Unable to parse XLSX file. Check that the file is a valid .xlsx workbook.",
            status_code=422,
        ) from exc


def read_catalogue_file(content: bytes, file_type: str) -> pd.DataFrame:
    """Dispatch to the appropriate parser based on file type."""
    if file_type == "csv":
        return read_csv(content)
    if file_type == "xlsx":
        return read_xlsx(content)
    raise IngestionError(f"Unsupported file type '{file_type}'.", status_code=415)


def _column_is_empty(series: pd.Series) -> bool:
    """Return True when every value in the column is null or blank."""
    if series.isna().all():
        return True
    as_text = series.fillna("").astype(str).str.strip()
    return bool(as_text.eq("").all())


def extract_column_names(df: pd.DataFrame) -> list[str]:
    """Return normalized string column names."""
    return [str(column).strip() for column in df.columns]


def detect_empty_columns(df: pd.DataFrame) -> list[str]:
    """Return names of columns that contain no usable values."""
    return [str(column) for column in df.columns if _column_is_empty(df[column])]


def count_duplicate_rows(df: pd.DataFrame) -> int:
    """Count rows that duplicate an earlier row in the dataframe."""
    return int(df.duplicated(keep="first").sum())


def _json_safe_value(value: Any) -> Any:
    """Convert pandas/numpy cell values into JSON-serializable Python values."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if pd.isna(value):
        return None
    if isinstance(value, (bool, int, float, str)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return value
    return str(value)


def build_preview_rows(df: pd.DataFrame, limit: int | None = None) -> list[dict[str, Any]]:
    """Return the first few parsed rows as plain dictionaries."""
    row_limit = limit or settings.ingestion_preview_rows
    preview: list[dict[str, Any]] = []

    for _, row in df.head(row_limit).iterrows():
        preview.append({str(key): _json_safe_value(value) for key, value in row.items()})

    return preview


def profile_dataframe(df: pd.DataFrame) -> IngestionProfile:
    """Build a structural profile for a parsed supplier catalogue."""
    if df.empty:
        raise IngestionError(
            "Uploaded file contains headers but no data rows.",
            status_code=400,
        )

    column_names = extract_column_names(df)
    empty_columns = detect_empty_columns(df)
    column_details = [
        ColumnInfo(name=name, is_empty=name in empty_columns) for name in column_names
    ]

    return IngestionProfile(
        rows=len(df),
        columns=len(column_names),
        column_names=column_names,
        column_details=column_details,
        duplicate_rows=count_duplicate_rows(df),
        empty_columns=empty_columns,
        preview=build_preview_rows(df),
    )


def process_catalogue_upload(filename: str | None, content: bytes) -> IngestionResponse:
    """
    Validate, parse, and profile an uploaded supplier catalogue.

    The file is processed entirely in memory and is not persisted.
    """
    safe_filename = sanitize_filename(filename)
    file_type = validate_extension(safe_filename)
    size_bytes = len(content)
    validate_file_size(size_bytes)

    dataframe = read_catalogue_file(content, file_type)
    profile = profile_dataframe(dataframe)

    return IngestionResponse(
        status=IngestionStatus.SUCCESS,
        file=FileMetadata(
            filename=safe_filename,
            file_type=file_type,
            size_bytes=size_bytes,
        ),
        profile=profile,
    )
