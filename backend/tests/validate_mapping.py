"""
Validation script for deterministic supplier column mapping.

Run from the backend directory:
    python tests/validate_mapping.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app  # noqa: E402
from app.models.mapping import MappingType  # noqa: E402
from app.services.column_mapper import map_columns, normalize_header  # noqa: E402
from app.services.ingestion import process_catalogue_upload  # noqa: E402

FIXTURES_DIR = Path(__file__).parent / "fixtures"
CSV_FIXTURE = FIXTURES_DIR / "sample_catalogue.csv"


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def find_mapping(source_column: str, columns: list[str]):
    results = map_columns(columns)
    for result in results:
        if result.source_column == source_column:
            return result
    raise AssertionError(f"Mapping not found for column: {source_column}")


def test_exact_header() -> None:
    result = find_mapping("brand_name", ["brand_name"])
    assert_true(result.mapping_type == MappingType.EXACT, "Expected EXACT mapping")
    assert_true(result.target_field == "brand_name", "Expected brand_name target")
    assert_true(result.confidence == 1.0, "Expected confidence 1.0")
    print("PASS  exact header")


def test_known_alias() -> None:
    result = find_mapping("Manufacturer Part No", ["Manufacturer Part No"])
    assert_true(result.mapping_type == MappingType.ALIAS, "Expected ALIAS mapping")
    assert_true(
        result.target_field == "manufacturer_part_number",
        "Expected manufacturer_part_number target",
    )
    print("PASS  known alias")


def test_capitalization_differences() -> None:
    result = find_mapping("BRAND NAME", ["BRAND NAME"])
    assert_true(result.mapping_type == MappingType.EXACT, "Expected EXACT mapping")
    assert_true(result.target_field == "brand_name", "Expected brand_name target")
    print("PASS  capitalization differences")


def test_underscore_hyphen_differences() -> None:
    assert_true(
        normalize_header("manufacturer_part_no") == normalize_header("Manufacturer-Part-No."),
        "Normalization should make headers comparable",
    )
    result = find_mapping(
        "manufacturer_part_no",
        ["manufacturer_part_no"],
    )
    assert_true(result.mapping_type == MappingType.ALIAS, "Expected ALIAS mapping")
    assert_true(
        result.target_field == "manufacturer_part_number",
        "Expected manufacturer_part_number target",
    )
    print("PASS  underscore/hyphen differences")


def test_technical_attribute_unmapped() -> None:
    result = find_mapping("Voltage", ["Voltage"])
    assert_true(result.mapping_type == MappingType.UNMAPPED, "Expected UNMAPPED mapping")
    assert_true(result.target_field is None, "Technical attribute should have no target")
    assert_true(
        "attribute extraction" in result.reason.lower(),
        "Expected technical attribute reason",
    )
    print("PASS  technical attribute unmapped")


def test_unknown_header_unmapped() -> None:
    result = find_mapping("Random Supplier Field", ["Random Supplier Field"])
    assert_true(result.mapping_type == MappingType.UNMAPPED, "Expected UNMAPPED mapping")
    assert_true(result.target_field is None, "Unknown header should have no target")
    print("PASS  unknown header unmapped")


def test_ambiguous_header() -> None:
    result = find_mapping("Part Number", ["Part Number"])
    assert_true(result.mapping_type == MappingType.AMBIGUOUS, "Expected AMBIGUOUS mapping")
    assert_true(result.target_field is None, "Ambiguous header should have no target")
    assert_true(
        "manufacturer_part_number" in result.reason and "part_number" in result.reason,
        "Ambiguous reason should list candidate fields",
    )
    print("PASS  ambiguous header")


def test_example_request_shape() -> None:
    columns = [
        "Manufacturer Part No",
        "Brand",
        "Product Description",
        "UPC",
        "Voltage",
        "Random Supplier Field",
    ]
    results = map_columns(columns)

    mpn = find_mapping("Manufacturer Part No", columns)
    brand = find_mapping("Brand", columns)
    description = find_mapping("Product Description", columns)
    upc = find_mapping("UPC", columns)
    voltage = find_mapping("Voltage", columns)
    random_field = find_mapping("Random Supplier Field", columns)

    assert_true(mpn.mapping_type == MappingType.ALIAS, "MPN should be ALIAS")
    assert_true(brand.mapping_type in {MappingType.EXACT, MappingType.ALIAS}, "Brand mapped")
    assert_true(description.target_field == "long_description", "Description mapped")
    assert_true(upc.target_field == "upc", "UPC mapped")
    assert_true(voltage.mapping_type == MappingType.UNMAPPED, "Voltage unmapped")
    assert_true(random_field.mapping_type == MappingType.UNMAPPED, "Random field unmapped")
    assert_true(len(results) == 6, "Should return one mapping per column")
    print("PASS  example request shape")


def test_map_columns_endpoint() -> None:
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        response = client.post(
            "/api/ingestion/map-columns",
            json={"columns": ["Brand", "Part Number", "Voltage"]},
        )

    assert_true(response.status_code == 200, "map-columns should return 200")
    payload = response.json()
    assert_true(len(payload["mappings"]) == 3, "Expected 3 mappings")
    print("PASS  map-columns endpoint")


def test_existing_endpoints_still_work() -> None:
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        health = client.get("/health")
        health_db = client.get("/health/db")
        with CSV_FIXTURE.open("rb") as handle:
            upload = client.post(
                "/api/ingestion/upload",
                files={"file": ("sample_catalogue.csv", handle, "text/csv")},
            )

    assert_true(health.status_code == 200, "/health should return 200")
    assert_true(health_db.status_code in {200, 503}, "/health/db should return 200 or 503")
    assert_true(upload.status_code == 200, "/api/ingestion/upload should still work")
    print("PASS  existing endpoints still work")


def main() -> None:
    test_exact_header()
    test_known_alias()
    test_capitalization_differences()
    test_underscore_hyphen_differences()
    test_technical_attribute_unmapped()
    test_unknown_header_unmapped()
    test_ambiguous_header()
    test_example_request_shape()
    test_map_columns_endpoint()
    test_existing_endpoints_still_work()
    print("\nAll column mapping validation checks passed.")


if __name__ == "__main__":
    main()
