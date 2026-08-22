"""
Validation script for supplier catalogue ingestion.

Run from the backend directory:
    python tests/validate_ingestion.py
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.services.ingestion import (  # noqa: E402
    IngestionError,
    process_catalogue_upload,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
CSV_FIXTURE = FIXTURES_DIR / "sample_catalogue.csv"


def build_xlsx_fixture() -> bytes:
    """Create an in-memory XLSX catalogue for testing."""
    dataframe = pd.DataFrame(
        [
            {"MPN": "X-100", "Brand": "Acme", "Description": "Pump", "Voltage": "120 V"},
            {"MPN": "X-200", "Brand": "Beta", "Description": "Valve", "Voltage": "240 V"},
            {"MPN": "X-100", "Brand": "Acme", "Description": "Pump", "Voltage": "120 V"},
        ]
    )
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        dataframe.to_excel(writer, index=False)
    return buffer.getvalue()


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def test_csv_upload() -> None:
    content = CSV_FIXTURE.read_bytes()
    response = process_catalogue_upload("supplier_catalogue.csv", content)

    assert_true(response.status.value == "success", "CSV status should be success")
    assert_true(response.file.file_type == "csv", "CSV file type mismatch")
    assert_true(response.profile.rows == 4, f"Expected 4 rows, got {response.profile.rows}")
    assert_true(response.profile.columns == 4, f"Expected 4 columns, got {response.profile.columns}")
    assert_true(response.profile.duplicate_rows == 1, "Expected 1 duplicate row")
    assert_true(len(response.profile.preview) == 4, "Preview should include up to 4 rows")
    assert_true("MPN" in response.profile.column_names, "MPN column missing")
    print("PASS  CSV upload")


def test_xlsx_upload() -> None:
    content = build_xlsx_fixture()
    response = process_catalogue_upload("supplier_catalogue.xlsx", content)

    assert_true(response.status.value == "success", "XLSX status should be success")
    assert_true(response.file.file_type == "xlsx", "XLSX file type mismatch")
    assert_true(response.profile.rows == 3, f"Expected 3 rows, got {response.profile.rows}")
    assert_true(response.profile.columns == 4, f"Expected 4 columns, got {response.profile.columns}")
    assert_true(response.profile.duplicate_rows == 1, "Expected 1 duplicate row")
    assert_true(len(response.profile.preview) == 3, "Preview should include 3 rows")
    print("PASS  XLSX upload")


def test_invalid_extension() -> None:
    try:
        process_catalogue_upload("catalogue.pdf", b"not-a-real-file")
        raise AssertionError("PDF upload should have been rejected")
    except IngestionError as exc:
        assert_true(exc.status_code == 415, "Invalid extension should return 415")
    print("PASS  invalid extension rejected")


def test_empty_file() -> None:
    try:
        process_catalogue_upload("empty.csv", b"")
        raise AssertionError("Empty file should have been rejected")
    except IngestionError as exc:
        assert_true(exc.status_code == 400, "Empty file should return 400")
    print("PASS  empty file rejected")


def test_file_size_limit() -> None:
    oversized = b"x" * (settings.max_upload_size_bytes + 1)
    try:
        process_catalogue_upload("large.csv", oversized)
        raise AssertionError("Oversized file should have been rejected")
    except IngestionError as exc:
        assert_true(exc.status_code == 413, "Oversized file should return 413")
    print("PASS  oversized file rejected")


def test_health_endpoints() -> None:
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        health = client.get("/health")
        health_db = client.get("/health/db")

    assert_true(health.status_code == 200, "/health should return 200")
    assert_true(health.json()["status"] == "ok", "/health body mismatch")
    assert_true(health_db.status_code in {200, 503}, "/health/db should return 200 or 503")
    print("PASS  health endpoints")


def main() -> None:
    test_csv_upload()
    test_xlsx_upload()
    test_invalid_extension()
    test_empty_file()
    test_file_size_limit()
    test_health_endpoints()
    print("\nAll ingestion validation checks passed.")


if __name__ == "__main__":
    main()
