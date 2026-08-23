"""
Validation script for the end-to-end enrichment pipeline.

Run from the backend directory:
    python tests/validate_pipeline.py

Uses a fake extractor so it runs fully offline (no Gemini, no MongoDB).
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app  # noqa: E402
from app.models.mapping import ColumnMappingResult  # noqa: E402
from app.models.product import (  # noqa: E402
    AttributeStatus,
    Product,
    ProductAttribute,
    ValidationStatus,
)
from app.services.delivery import DELIVERY_COLUMNS, product_to_delivery_row  # noqa: E402
from app.services.pipeline import PipelineResult, run_pipeline  # noqa: E402
from app.services.validation import validate_product  # noqa: E402

SAMPLE_CSV = (
    "MPN,Brand,Manufacturer,Description,Voltage\n"
    "MPN-001,Acme,Acme Industrial,Centrifugal Pump,120 V\n"
    "MPN-002,Beta,Beta Corp,Industrial Valve,240 V\n"
    "MPN-003,Gamma,,Motor Assembly,\n"
)


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def fake_extractor(row: dict, mappings: list[ColumnMappingResult]) -> Product:
    """Deterministic offline stand-in for Gemini extraction."""
    product = Product()
    product.identity.manufacturer_name = row.get("Manufacturer")
    product.identity.brand_name = row.get("Brand")
    product.identity.manufacturer_part_number = row.get("MPN")
    product.identity.product_name = row.get("Description")
    if row.get("Voltage"):
        product.attributes.append(
            ProductAttribute(
                label="Voltage",
                raw_value=row["Voltage"],
                value=row["Voltage"].split()[0] if row["Voltage"] else None,
                normalized_value=row["Voltage"],
                uom=row["Voltage"].split()[-1] if row["Voltage"] else None,
                status=AttributeStatus.EXTRACTED,
                confidence=0.9,
            )
        )
    return product


def test_pipeline_offline_success() -> None:
    result = run_pipeline(
        content=SAMPLE_CSV.encode("utf-8"),
        filename="sample.csv",
        extractor=fake_extractor,
        persist=False,
    )
    assert_true(isinstance(result, PipelineResult), "Expected PipelineResult")
    assert_true(result.total_rows == 3, f"Expected 3 rows, got {result.total_rows}")
    assert_true(result.succeeded == 3, f"Expected 3 succeeded, got {result.succeeded}")
    assert_true(result.failed == 0, f"Expected 0 failed, got {result.failed}")
    assert_true(result.delivery_csv.strip(), "Delivery CSV should not be empty")

    reader = list(csv.DictReader(io.StringIO(result.delivery_csv)))
    assert_true(len(reader) == 3, "Delivery CSV should have 3 rows")
    assert_true(
        list(reader[0].keys()) == DELIVERY_COLUMNS,
        "Delivery CSV headers must match DELIVERY_COLUMNS",
    )
    assert_true(
        reader[0]["manufacturer_part_number"] == "MPN-001",
        "First row MPN mismatch",
    )
    assert_true(reader[2]["validation_status"] == "NEEDS_REVIEW", "Row 3 missing fields -> NEEDS_REVIEW")
    print("PASS  offline pipeline success + delivery CSV")


def test_pipeline_records_failures() -> None:
    def broken_extractor(row, mappings):
        raise RuntimeError("simulated extraction failure")

    result = run_pipeline(
        content=SAMPLE_CSV.encode("utf-8"),
        filename="broken.csv",
        extractor=broken_extractor,
        persist=False,
    )
    assert_true(result.succeeded == 0, "No rows should succeed")
    assert_true(result.failed == 3, "All rows should fail")
    assert_true(all(r.status == "error" for r in result.rows), "Rows should be marked error")
    assert_true(all(r.error for r in result.rows), "Errors should be captured")
    assert_true("," in result.delivery_csv and "\n" in result.delivery_csv, "Empty CSV still has header")
    print("PASS  pipeline records failures without faking success")


def test_validate_product_flags_missing() -> None:
    product = Product()
    product.identity.brand_name = "Acme"
    product.identity.manufacturer_part_number = "MPN-1"
    validated = validate_product(product)
    assert_true(
        validated.quality.validation_status == ValidationStatus.NEEDS_REVIEW,
        "Missing required fields -> NEEDS_REVIEW",
    )
    assert_true(validated.quality.human_review_required is True, "human_review_required should be True")
    assert_true("manufacturer_name" in validated.quality.missing_fields, "manufacturer_name should be missing")
    print("PASS  validate_product flags missing identity fields")


def test_validate_product_complete() -> None:
    product = Product()
    product.identity.manufacturer_name = "Acme Industrial"
    product.identity.brand_name = "Acme"
    product.identity.manufacturer_part_number = "MPN-1"
    product.identity.product_name = "Pump"
    validated = validate_product(product)
    assert_true(
        validated.quality.validation_status == ValidationStatus.VALID,
        "Complete identity -> VALID",
    )
    print("PASS  validate_product marks complete records VALID")


def test_delivery_row_shape() -> None:
    product = Product()
    product.identity.manufacturer_name = "Acme"
    product.identity.manufacturer_part_number = "MPN-1"
    product.attributes.append(
        ProductAttribute(
            label="Voltage",
            raw_value="120 V",
            value="120",
            normalized_value="120 V",
            uom="V",
            status=AttributeStatus.EXTRACTED,
            confidence=0.9,
        )
    )
    row = product_to_delivery_row(product)
    assert_true("attributes" in row, "Delivery row should include attributes JSON")
    assert_true(row["manufacturer_name"] == "Acme", "Delivery row identity mismatch")
    print("PASS  delivery row shape")


def test_export_endpoint_returns_csv() -> None:
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        response = client.get("/api/export/delivery")
        assert_true(response.status_code == 200, "/api/export/delivery should return 200")
        assert_true(
            response.headers["content-type"].startswith("text/csv"),
            "Response should be text/csv",
        )
        header = response.text.splitlines()[0]
        assert_true("product_id" in header, "CSV header should contain product_id")
    print("PASS  export delivery endpoint returns CSV")


def test_products_endpoint_degrades() -> None:
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        response = client.get("/api/products")
        assert_true(response.status_code == 200, "/api/products should return 200")
        assert_true(isinstance(response.json(), list), "Should return a list")
    print("PASS  products endpoint degrades without database")


def test_pipeline_run_endpoint_registered() -> None:
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        response = client.post(
            "/api/pipeline/run",
            params={"persist": "false"},
            files={"file": ("sample.csv", SAMPLE_CSV.encode("utf-8"), "text/csv")},
        )
        assert_true(response.status_code == 200, "/api/pipeline/run should return 200")
        payload = response.json()
        assert_true("delivery_csv" in payload, "Response should include delivery_csv")
        assert_true("rows" in payload, "Response should include rows")
        assert_true(payload["total_rows"] == 3, "Should report 3 rows")
    print("PASS  pipeline run endpoint returns structure")


def main() -> None:
    test_pipeline_offline_success()
    test_pipeline_records_failures()
    test_validate_product_flags_missing()
    test_validate_product_complete()
    test_delivery_row_shape()
    test_export_endpoint_returns_csv()
    test_products_endpoint_degrades()
    test_pipeline_run_endpoint_registered()
    print("\nAll pipeline validation checks passed.")


if __name__ == "__main__":
    main()
