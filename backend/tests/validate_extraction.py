"""
Validation script for Gemini product extraction.

Run from the backend directory:
    python tests/validate_extraction.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.models.mapping import ColumnMappingResult, MappingType  # noqa: E402
from app.models.product import AttributeStatus, Product, ValidationStatus  # noqa: E402
from app.services.column_mapper import map_columns  # noqa: E402
from app.services.gemini import (  # noqa: E402
    ExtractionError,
    apply_deterministic_mappings,
    extract_product,
    split_row_by_mappings,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
CSV_FIXTURE = FIXTURES_DIR / "sample_catalogue.csv"


def assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def test_config_loads_correctly() -> None:
    assert_true(hasattr(settings, "gemini_api_key"), "Settings should define gemini_api_key")
    assert_true(hasattr(settings, "gemini_model"), "Settings should define gemini_model")
    assert_true(settings.gemini_model, "Gemini model should have a default")
    print("PASS  configuration loads correctly")


def test_missing_api_key_error() -> None:
    from fastapi.testclient import TestClient

    import app.services.gemini as gemini_module

    original_key = settings.gemini_api_key
    settings.gemini_api_key = None
    gemini_module._client = None

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/extraction/product",
                json={"row": {"Brand": "Acme"}, "mappings": []},
            )
        assert_true(response.status_code == 503, "Missing API key should return 503")
        assert_true(
            "GEMINI_API_KEY" in response.json()["detail"],
            "Missing API key response should mention GEMINI_API_KEY",
        )
        if original_key:
            assert_true(
                original_key not in response.text,
                "Response must not include the API key",
            )
    finally:
        settings.gemini_api_key = original_key
        gemini_module._client = None

    print("PASS  missing API key produces clear error")


def test_product_validation_works() -> None:
    sample = {
        "identity": {
            "manufacturer_name": "Acme Industrial",
            "brand_name": "Acme",
            "manufacturer_part_number": "MPN-001",
            "product_name": "Centrifugal Pump",
            "trade_name": None,
            "alternate_part_numbers": [],
        },
        "attributes": [
            {
                "label": "Voltage",
                "raw_value": "120 V",
                "value": "120",
                "normalized_value": "120 V",
                "uom": "V",
                "status": AttributeStatus.EXTRACTED,
                "confidence": 0.95,
                "evidence_ids": ["column:Voltage"],
                "is_valid": True,
                "validation_messages": [],
            }
        ],
        "quality": {
            "confidence_score": 0.9,
            "validation_status": ValidationStatus.VALID,
            "human_review_required": False,
            "missing_fields": [],
            "validation_errors": [],
            "warnings": [],
        },
        "source": {
            "source_file": "sample.csv",
            "source_row": 1,
            "source_type": "csv",
        },
    }

    product = Product.model_validate(sample)
    assert_true(product.identity.brand_name == "Acme", "Product validation failed")
    print("PASS  Product validation works")


def test_deterministic_mapping_merge() -> None:
    product = Product()
    mapped_fields = {
        "brand_name": "Acme",
        "manufacturer_part_number": "MPN-001",
        "long_description": "Industrial pump",
    }
    merged = apply_deterministic_mappings(product, mapped_fields)
    assert_true(merged.identity.brand_name == "Acme", "Brand should be merged")
    assert_true(
        merged.identity.manufacturer_part_number == "MPN-001",
        "MPN should be merged",
    )
    assert_true(
        merged.descriptions.long_description == "Industrial pump",
        "Description should be merged",
    )
    print("PASS  deterministic mapping merge")


def test_split_row_by_mappings() -> None:
    row = {
        "Brand": "Acme",
        "Manufacturer Part No": "MPN-001",
        "Voltage": "120 V",
        "Random Supplier Field": "abc",
    }
    mappings = map_columns(list(row.keys()))
    mapped, unmapped, ambiguous = split_row_by_mappings(row, mappings)

    assert_true("brand_name" in mapped, "Brand should be deterministically mapped")
    assert_true("Voltage" in unmapped, "Voltage should remain unmapped technical")
    print("PASS  split row by mappings")


def test_extraction_endpoint_registered() -> None:
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        openapi = client.get("/openapi.json")
    assert_true(openapi.status_code == 200, "OpenAPI schema should be available")
    assert_true(
        "/api/extraction/product" in openapi.json()["paths"],
        "Extraction route not registered",
    )
    print("PASS  extraction endpoint registered")


def test_existing_endpoints_still_work() -> None:
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        health = client.get("/health")
        health_db = client.get("/health/db")
        mapping = client.post(
            "/api/ingestion/map-columns",
            json={"columns": ["Brand", "Voltage"]},
        )
        with CSV_FIXTURE.open("rb") as handle:
            upload = client.post(
                "/api/ingestion/upload",
                files={"file": ("sample_catalogue.csv", handle, "text/csv")},
            )

    assert_true(health.status_code == 200, "/health should return 200")
    assert_true(health_db.status_code in {200, 503}, "/health/db should return 200 or 503")
    assert_true(mapping.status_code == 200, "/api/ingestion/map-columns should work")
    assert_true(upload.status_code == 200, "/api/ingestion/upload should work")
    print("PASS  existing endpoints still work")


def test_real_gemini_extraction_if_configured() -> None:
    if not settings.gemini_api_key:
        print("SKIP  real Gemini extraction (GEMINI_API_KEY not configured)")
        return

    row = {
        "Manufacturer Part No": "MPN-001",
        "Brand": "Acme",
        "Description": "Centrifugal pump for industrial fluid handling",
        "Voltage": "120 V",
    }
    mappings = map_columns(list(row.keys()))

    product = extract_product(row, mappings)
    assert_true(isinstance(product, Product), "Expected Product instance")
    assert_true(product.identity.brand_name == "Acme", "Deterministic brand should be preserved")
    assert_true(
        product.identity.manufacturer_part_number == "MPN-001",
        "Deterministic MPN should be preserved",
    )

    payload = product.model_dump(mode="json")
    payload_text = json.dumps(payload)
    assert_true(settings.gemini_api_key not in payload_text, "Product JSON must not contain API key")
    print("PASS  real Gemini extraction")


class _FakeAPIError(Exception):
    """Mimics google-genai errors, which expose an HTTP ``code``."""

    def __init__(self, code: int) -> None:
        super().__init__(f"HTTP {code}")
        self.code = code


class _FakeResponse:
    def __init__(self, product: Product) -> None:
        self.parsed = product
        self.text = None


def _with_fake_gemini(script: dict[str, list]) -> tuple[list[str], object]:
    """
    Patch the Gemini client so each model returns/raises a scripted sequence.
    Returns (call log, restore function).
    """
    from types import SimpleNamespace

    from app.services import gemini as gemini_service

    calls: list[str] = []

    def generate_content(model: str, contents: str, config: object) -> _FakeResponse:
        calls.append(model)
        outcome = script[model].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return _FakeResponse(outcome)

    fake_client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    fake_types = SimpleNamespace(GenerateContentConfig=lambda **kw: kw)
    saved = (
        gemini_service._client,
        gemini_service._genai_types,
        settings.gemini_api_key,
        settings.gemini_model,
        settings.gemini_fallback_models,
        settings.gemini_retry_backoff_s,
    )
    gemini_service._client = fake_client
    gemini_service._genai_types = fake_types
    settings.gemini_api_key = "test-key"
    settings.gemini_model = "model-a"
    settings.gemini_fallback_models = "model-b"
    settings.gemini_retry_backoff_s = 0.0

    def restore() -> None:
        (
            gemini_service._client,
            gemini_service._genai_types,
            settings.gemini_api_key,
            settings.gemini_model,
            settings.gemini_fallback_models,
            settings.gemini_retry_backoff_s,
        ) = saved

    return calls, restore


def test_retired_model_falls_back() -> None:
    from app.services.gemini import call_gemini_for_product

    good = Product()
    good.identity.brand_name = "Acme"
    calls, restore = _with_fake_gemini({"model-a": [_FakeAPIError(404)], "model-b": [good]})
    try:
        product = call_gemini_for_product("{}")
    finally:
        restore()
    assert_true(product.identity.brand_name == "Acme", "Fallback model result expected")
    assert_true(calls == ["model-a", "model-b"], f"404 should skip immediately, got {calls}")
    print("PASS  retired model (404) skips straight to fallback")


def test_busy_model_retries_then_succeeds() -> None:
    from app.services.gemini import call_gemini_for_product

    good = Product()
    calls, restore = _with_fake_gemini(
        {"model-a": [_FakeAPIError(503), _FakeAPIError(429), good], "model-b": []}
    )
    try:
        call_gemini_for_product("{}")
    finally:
        restore()
    assert_true(calls == ["model-a"] * 3, f"503/429 should retry same model, got {calls}")
    print("PASS  busy/rate-limited model (503/429) retried with backoff")


def test_bad_key_fails_fast() -> None:
    from app.services.gemini import call_gemini_for_product

    calls, restore = _with_fake_gemini({"model-a": [_FakeAPIError(403)], "model-b": [Product()]})
    try:
        call_gemini_for_product("{}")
        raise AssertionError("A rejected key must raise ExtractionError")
    except ExtractionError as exc:
        assert_true("API key" in exc.message, "Error should mention the API key")
    finally:
        restore()
    assert_true(calls == ["model-a"], f"Bad key should not try other models, got {calls}")
    print("PASS  rejected API key (403) fails fast with clear message")


def test_all_models_failing_raises() -> None:
    from app.services.gemini import call_gemini_for_product

    calls, restore = _with_fake_gemini(
        {"model-a": [_FakeAPIError(503)] * 3, "model-b": [_FakeAPIError(503)] * 3}
    )
    try:
        call_gemini_for_product("{}")
        raise AssertionError("Exhausted models must raise, never fake a Product")
    except ExtractionError as exc:
        assert_true(exc.status_code == 502, "Exhausted models should be a 502")
    finally:
        restore()
    assert_true(len(calls) == 6, f"Expected 3 attempts x 2 models, got {len(calls)}")
    print("PASS  every model failing raises ExtractionError (no fake product)")


def main() -> None:
    test_retired_model_falls_back()
    test_busy_model_retries_then_succeeds()
    test_bad_key_fails_fast()
    test_all_models_failing_raises()
    test_config_loads_correctly()
    test_missing_api_key_error()
    test_product_validation_works()
    test_deterministic_mapping_merge()
    test_split_row_by_mappings()
    test_extraction_endpoint_registered()
    test_existing_endpoints_still_work()
    test_real_gemini_extraction_if_configured()
    print("\nAll extraction validation checks passed.")


if __name__ == "__main__":
    main()
