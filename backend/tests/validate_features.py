"""
Validation script for normalization, review, stats and export features.

Run from the backend directory:
    python tests/validate_features.py

Offline by default; MongoDB-backed checks run only if MongoDB is reachable.
"""

from __future__ import annotations

import asyncio
import io
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings  # noqa: E402
from app.models.mapping import ColumnMappingResult  # noqa: E402
from app.models.product import (  # noqa: E402
    AttributeStatus,
    Product,
    ProductAttribute,
    ReviewAction,
    ValidationStatus,
)
from app.services.ingestion import IngestionError  # noqa: E402
from app.services.normalizer import normalize_attribute, normalize_value  # noqa: E402
from app.services.pipeline import run_pipeline  # noqa: E402
from app.services.validation import validate_product  # noqa: E402

SAMPLE_FILE = BACKEND_ROOT.parent / "public" / "samples" / "riverside_supply_catalogue.csv"

# (raw text, expected normalized text, expected unit)
NORMALIZATION_CASES: list[tuple[str, str, str | None]] = [
    ("120 volts", "120 V", "V"),
    ("230V", "230 V", "V"),
    ("400v", "400 V", "V"),
    ("208-240 V", "208-240 V", "V"),
    ("1.5 HP", "1.5 hp", "hp"),
    ("3 horsepower", "3 hp", "hp"),
    ("1/2 HP", "0.5 hp", "hp"),
    ("2.2 kilowatts", "2.2 kW", "kW"),
    ("1-1/2 in", "1.5 in", "in"),
    ('2"', "2 in", "in"),
    ("2 inch", "2 in", "in"),
    ("25 mm", "25 mm", "mm"),
    ("600 psi WOG", "600 psi", "psi"),
    ("10 bar", "10 bar", "bar"),
    ("38 lbs", "38 lb", "lb"),
    ("24.5 kg", "24.5 kg", "kg"),
    ("1,200 RPM", "1200 RPM", "RPM"),
    ("Rated voltage: 120 volts", "120 V", "V"),
]


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def test_normalization_table() -> None:
    for raw, expected, unit in NORMALIZATION_CASES:
        result = normalize_value(raw)
        assert_true(result is not None, f"{raw!r} returned None")
        assert_true(
            result.normalized == expected and result.uom == unit,
            f"{raw!r} -> {result.normalized!r}/{result.uom}, expected {expected!r}/{unit}",
        )
    print(f"PASS  {len(NORMALIZATION_CASES)} unit normalization cases")


def test_normalizer_never_guesses() -> None:
    frame = normalize_value("56C frame")
    assert_true(frame is not None and not frame.recognized, "'56C frame' must not become °C")
    text = normalize_value("Stainless steel")
    assert_true(text is not None and text.normalized == "Stainless steel", "Text must be unchanged")
    assert_true(normalize_value("") is None and normalize_value(None) is None, "Empty -> None")
    print("PASS  normalizer leaves unknown text unchanged (no guessing)")


def test_wrong_unit_for_label_is_flagged() -> None:
    attribute = normalize_attribute(ProductAttribute(label="Voltage", raw_value="3 in"))
    assert_true(attribute.is_valid is False, "Voltage measured in inches must be invalid")
    assert_true(any("expected V" in m for m in attribute.validation_messages), "Explain why")
    good = normalize_attribute(ProductAttribute(label="Voltage", raw_value="120 volts"))
    assert_true(good.is_valid is True and good.uom == "V", "120 volts should be a valid voltage")
    print("PASS  unit checked against attribute (Voltage in 'in' is flagged)")


def test_uom_problem_makes_warning() -> None:
    product = Product()
    product.identity.manufacturer_name = "Acme"
    product.identity.brand_name = "Acme"
    product.identity.manufacturer_part_number = "A-1"
    product.identity.product_name = "Pump"
    product.attributes.append(normalize_attribute(ProductAttribute(label="Weight", raw_value="9 V")))
    validate_product(product)
    assert_true(
        product.quality.validation_status == ValidationStatus.WARNING,
        f"Complete identity + bad unit -> WARNING, got {product.quality.validation_status}",
    )
    assert_true(product.quality.human_review_required, "WARNING needs human review")
    assert_true(product.quality.warnings, "Warning reason should be recorded")
    print("PASS  bad unit on a complete record -> WARNING with reason")


def _complete_product() -> Product:
    product = Product()
    product.identity.manufacturer_name = "Acme"
    product.identity.brand_name = "Acme"
    product.identity.manufacturer_part_number = "A-1"
    product.identity.product_name = "Pump"
    return product


def test_physical_specs_and_new_units() -> None:
    """Found by eval/run_eval.py: weights live in physical_specifications, and a
    garbled temperature unit from the model was not flagged."""
    from app.services.normalizer import normalize_product

    product = _complete_product()
    product.physical_specifications.weight = 38.0
    product.physical_specifications.weight_uom = "lbs"
    product.physical_specifications.length = 50.0
    product.physical_specifications.length_uom = "Feet"
    validate_product(normalize_product(product))
    specs = product.physical_specifications
    assert_true(specs.weight_uom == "lb" and specs.length_uom == "ft", f"canonical: {specs}")
    assert_true(product.quality.validation_status == ValidationStatus.VALID, "clean -> VALID")

    product = _complete_product()
    product.physical_specifications.weight = 2.0
    product.physical_specifications.weight_uom = "V"
    validate_product(normalize_product(product))
    assert_true(
        product.quality.validation_status == ValidationStatus.WARNING
        and any("Weight" in w for w in product.quality.warnings),
        f"weight in volts must warn: {product.quality}",
    )

    product = _complete_product()
    garbled = "200 \u0084\u0192"  # a garbled "°C" that Gemini returned once
    product.attributes.append(ProductAttribute(label="Max temperature", raw_value=garbled))
    validate_product(normalize_product(product))
    assert_true(
        product.quality.validation_status == ValidationStatus.WARNING,
        "unreadable temperature unit must go to review",
    )
    flow = normalize_attribute(ProductAttribute(label="Flow Rate", raw_value="12 gpm"))
    assert_true(flow.normalized_value == "12 GPM" and flow.is_valid, f"flow: {flow}")
    print("PASS  physical-spec units canonical (lbs -> lb) and checked; temperature/flow units checked")


def test_identity_provenance() -> None:
    """Found by eval run 2: the model copied the brand into a blank manufacturer."""
    from app.models.mapping import MappingType
    from app.services.validation import enforce_identity_provenance

    mappings = [
        ColumnMappingResult(source_column="Mfr", target_field="manufacturer_name",
                            mapping_type=MappingType.ALIAS, confidence=0.9, reason="alias"),
        ColumnMappingResult(source_column="Part No.", target_field=None,
                            mapping_type=MappingType.AMBIGUOUS, confidence=0.5, reason="?"),
    ]
    product = _complete_product()
    product.identity.manufacturer_name = "Orbit Drives"  # invented: supplier cell is blank
    cleared = enforce_identity_provenance(product, {"Mfr": None, "Part No.": None}, mappings)
    validate_product(product)
    assert_true(cleared == ["manufacturer_name"], f"cleared {cleared}")
    assert_true(product.identity.manufacturer_name is None, "invented value removed")
    assert_true(product.quality.validation_status == ValidationStatus.NEEDS_REVIEW, "-> review")
    assert_true(any("Orbit Drives" in w for w in product.quality.warnings), "suggestion kept")

    product = _complete_product()
    cleared = enforce_identity_provenance(product, {"Mfr": "Acme", "Part No.": None}, mappings)
    assert_true(not cleared and product.identity.manufacturer_name == "Acme", "real value kept")
    assert_true(product.identity.manufacturer_part_number == "A-1", "uncertain mapping not trusted")
    print("PASS  identity values the supplier left blank are not invented (-> NEEDS_REVIEW)")


def _sample_extractor(row: dict, mappings: list[ColumnMappingResult]) -> Product:
    """Offline stand-in for Gemini that copies sample-catalogue columns."""
    product = Product()
    product.identity.manufacturer_part_number = row.get("Mfr Part #")
    product.identity.brand_name = row.get("Brand Name")
    product.identity.manufacturer_name = row.get("Manufacturer")
    product.identity.product_name = row.get("Item Description")
    for column in ("Voltage", "Power", "Size", "Pressure Rating", "Weight"):
        if row.get(column):
            product.attributes.append(
                ProductAttribute(
                    label=column,
                    raw_value=str(row[column]),
                    status=AttributeStatus.EXTRACTED,
                    confidence=0.9,
                )
            )
    return product


def test_sample_catalogue_end_to_end() -> None:
    content = SAMPLE_FILE.read_bytes()
    result = asyncio.run(
        run_pipeline(content, SAMPLE_FILE.name, extractor=_sample_extractor, persist=False)
    )
    assert_true(result.failed == 0, f"No row should fail, got {result.failed}")
    assert_true(result.total_rows == 14, f"Sample has 14 rows, got {result.total_rows}")
    assert_true(result.skipped == 1, f"Sample has 1 exact duplicate, got {result.skipped}")
    assert_true(result.succeeded == 13, f"13 unique rows should succeed, got {result.succeeded}")
    counts = result.status_counts
    assert_true(counts.get("NEEDS_REVIEW", 0) >= 2, f"Missing manufacturer/MPN rows: {counts}")
    assert_true(counts.get("WARNING", 0) >= 1, f"Unrecognised size ('90L frame') should warn: {counts}")
    assert_true("120 V" in result.delivery_csv, "Delivery CSV should hold normalized '120 V'")
    print(f"PASS  sample catalogue end-to-end (status counts {counts})")


def test_row_limit() -> None:
    saved = settings.max_rows_per_run
    settings.max_rows_per_run = 3
    try:
        asyncio.run(
            run_pipeline(
                SAMPLE_FILE.read_bytes(), "big.csv", extractor=_sample_extractor, persist=False
            )
        )
        raise AssertionError("Row limit should reject the file")
    except IngestionError as exc:
        assert_true(exc.status_code == 413 and "limit" in exc.message, "Clear 413 expected")
    finally:
        settings.max_rows_per_run = saved
    print("PASS  rows-per-run limit returns a clear 413")


def test_review_stats_export_with_mongo() -> None:
    """Persist the sample, review a product, check stats and export. Needs MongoDB."""
    from fastapi.testclient import TestClient

    from app.api.routes.pipeline import get_row_extractor
    from app.main import app

    app.dependency_overrides[get_row_extractor] = lambda: _sample_extractor
    try:
        with TestClient(app) as client:
            if client.get("/health/db").status_code != 200:
                print("SKIP  review/stats/export with MongoDB (no MongoDB reachable)")
                return
            _review_stats_export_checks(client)
    finally:
        app.dependency_overrides.clear()
    print("PASS  review (approve + correction + audit), stats, runs, filtered export")


def _review_stats_export_checks(client) -> None:  # noqa: ANN001 — TestClient
    run = client.post(
        "/api/pipeline/run",
        files={"file": ("riverside.csv", SAMPLE_FILE.read_bytes(), "text/csv")},
    ).json()
    try:
        assert_true(run["persisted_count"] == 13, f"All unique rows should persist: {run}")
        flagged = next(r for r in run["rows"] if r["validation_status"] == "NEEDS_REVIEW")
        pid = flagged["product_id"]

        product = client.get(f"/api/products/{pid}").json()
        assert_true(product["raw_source"], "Stored product should keep its raw source row")

        reviewed = client.post(
            f"/api/products/{pid}/review",
            json={
                "action": ReviewAction.APPROVE.value,
                "note": "confirmed with supplier",
                "corrections": {"manufacturer_name": "Volta Motors Ltd"},
            },
        ).json()
        assert_true(reviewed["quality"]["validation_status"] == "VALID", "Approve -> VALID")
        assert_true(reviewed["review"]["previous_status"] == "NEEDS_REVIEW", "Audit trail")
        assert_true(
            reviewed["identity"]["manufacturer_name"] == "Volta Motors Ltd", "Correction applied"
        )

        stats = client.get("/api/stats").json()
        assert_true(stats["total_products"] >= 13, "Stats should count stored products")
        assert_true(stats["uom_compliance_pct"] is not None, "UOM compliance computed")
        assert_true(any(r["run_id"] == run["run_id"] for r in stats["recent_runs"]), "Run saved")

        exported = client.get("/api/export/delivery?status=approved&format=json").json()
        assert_true(any(p["product_id"] == pid for p in exported), "Approved product exported")
        assert_true(
            all(p["quality"]["validation_status"] == "VALID" for p in exported), "Filter works"
        )
    finally:
        asyncio.run(_cleanup(run["run_id"]))


async def _cleanup(run_id: str) -> None:
    # A fresh client: the app's shared client is bound to the TestClient's event loop.
    from pymongo import AsyncMongoClient

    client: AsyncMongoClient = AsyncMongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
    try:
        db = client[settings.mongodb_database]
        await db["products"].delete_many({"run_id": run_id})
        await db["pipeline_runs"].delete_many({"run_id": run_id})
    finally:
        await client.close()


def test_database_diagnosis() -> None:
    """Connection failures map to a safe issue code; passwords never leak."""
    from pymongo.errors import InvalidURI, OperationFailure, ServerSelectionTimeoutError

    from app.core import database

    secret = "mongodb+srv://nexora:S3cretPass@cluster0.abc.mongodb.net/?retryWrites=true"
    redacted = database.redact_uri(f"cannot connect to {secret}")
    assert_true("S3cretPass" not in redacted and "nexora:" not in redacted, redacted)
    assert_true("cluster0.abc.mongodb.net" in redacted, "Host stays for debugging")

    auth = OperationFailure("bad auth : authentication failed", code=8000)
    assert_true(database.classify_database_error(auth) == "auth_failed", "Atlas bad auth")
    assert_true(
        database.classify_database_error(InvalidURI("bad uri")) == "invalid_uri", "Bad URI"
    )
    saved = settings.mongodb_uri
    try:
        settings.mongodb_uri = database.DEFAULT_LOCAL_URI
        timeout = ServerSelectionTimeoutError("localhost:27017 timed out")
        assert_true(
            database.classify_database_error(timeout) == "not_configured", "Unset URI on a host"
        )
        settings.mongodb_uri = "mongodb+srv://u:p@cluster0.abc.mongodb.net"
        assert_true(
            database.classify_database_error(timeout) == "unreachable", "IP not allow-listed"
        )
    finally:
        settings.mongodb_uri = saved
    for code, hint in database.ISSUE_HINTS.items():
        assert_true("mongodb" not in hint.lower() or "://" not in hint, f"{code} hint is safe")
    print("PASS  database failures classified (auth / URI / unset / unreachable), URI redacted")


def main() -> None:
    test_database_diagnosis()
    test_normalization_table()
    test_normalizer_never_guesses()
    test_wrong_unit_for_label_is_flagged()
    test_uom_problem_makes_warning()
    test_physical_specs_and_new_units()
    test_identity_provenance()
    test_sample_catalogue_end_to_end()
    test_row_limit()
    test_review_stats_export_with_mongo()
    print("\nAll feature validation checks passed.")


if __name__ == "__main__":
    main()
