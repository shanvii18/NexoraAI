"""
Validation script for the controlled vocabulary (labels and brand aliases).

Offline: label standardization, company keys, merge suggestions (including
cases that must NOT be merged), alias application.
With MongoDB (skipped if unreachable): the full loop through the API on the
sample catalogue: run -> suggestion -> reviewer approves -> stored products
updated -> the next run applies the alias.

Run from the backend directory:
    python tests/validate_vocabulary.py
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings  # noqa: E402
from app.models.product import AttributeStatus, Product, ProductAttribute  # noqa: E402
from app.services.vocabulary import (  # noqa: E402
    apply_brand_aliases,
    brand_merge_suggestions,
    canonical_label,
    company_key,
    label_groups,
)

SAMPLE_FILE = BACKEND_ROOT.parent / "public" / "samples" / "riverside_supply_catalogue.csv"
TEST_DB = "nexora_vocabulary_test"


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


def doc(brand: str | None, manufacturer: str | None, *labels: str) -> dict:
    return {"identity": {"brand_name": brand, "manufacturer_name": manufacturer}, "attributes": [{"label": l} for l in labels]}


def test_labels() -> None:
    cases = {
        "Max pressure": "Maximum Pressure",
        "Maximum Pressure": "Maximum Pressure",
        "MAX. PRESSURE": "Maximum Pressure",
        "Max temperature": "Maximum Temperature",
        "Power Rating": "Power",
        "Supply voltage": "Voltage",
        "No. of poles": "Number Of Poles",
        "Number of Poles": "Number Of Poles",
        "WOG Rating": "WOG Rating",
        "Coil Voltage": "Coil Voltage",  # a different quantity: must stay separate
        "Pressure Rating": "Pressure Rating",  # not assumed to equal maximum pressure
    }
    for raw, expected in cases.items():
        check(canonical_label(raw) == expected, f"canonical_label({raw!r}) = {canonical_label(raw)!r}, expected {expected!r}")
    check(canonical_label(None) is None and canonical_label("  ") is None, "empty labels stay empty")
    groups = label_groups([doc("A", "A", "Max pressure", "Voltage"), doc("A", "A", "Maximum Pressure", "Coil Voltage")])
    check(groups == [{"canonical": "Maximum Pressure", "variants": {"Max pressure": 1, "Maximum Pressure": 1}, "attributes": 2}], f"label_groups: {groups}")
    print("PASS labels: abbreviations + synonyms merge, distinct quantities stay apart")


def test_company_keys() -> None:
    check(company_key("Acme Fluidtech, Inc.") == company_key("ACME FLUIDTECH") == "acme fluidtech", "legal suffix, case, punctuation ignored")
    check(company_key("Co") == "co", "a one-word name is not stripped to nothing")
    check(company_key(None) is None, "None stays None")
    print("PASS company keys")


def test_suggestions() -> None:
    products = [
        doc("BlueRidge Pumps", "BlueRidge Pumps"),
        doc("BlueRidge", "BlueRidge Pumps"),
        doc("Kestrel", "Kestrel Ltd"),
        doc("KESTREL", "Kestrel"),
        doc("Volta", "Volta Electric"),  # different manufacturers: must not merge
        doc("Volta Motors", "Volta Motors Inc"),
        doc("Orbit", None),
        doc("Orbit Drives", None),  # no manufacturer evidence: prefix alone is too weak
    ]
    suggestions = {tuple(s.variants): s for s in brand_merge_suggestions(products)}
    check(set(suggestions) == {("BlueRidge", "BlueRidge Pumps"), ("KESTREL", "Kestrel")}, f"suggested groups: {set(suggestions)}")
    blue = suggestions[("BlueRidge", "BlueRidge Pumps")]
    check(blue.suggested == "BlueRidge Pumps" and blue.manufacturer == "BlueRidge Pumps", "prefers the spelling that equals the manufacturer")
    check("extends" in blue.reason and "case" in suggestions[("KESTREL", "Kestrel")].reason, "reasons explain the match")
    print("PASS suggestions: prefix within a manufacturer, case variants; no merge across manufacturers or without evidence")


def test_apply_aliases() -> None:
    product = Product()
    product.identity.brand_name = "Blueridge"
    apply_brand_aliases(product, {"blueridge": "BlueRidge Pumps"})
    check(product.identity.brand_name == "BlueRidge Pumps", "alias applied by key (case-insensitive)")
    check(product.quality.warnings == ["Brand 'Blueridge' standardized to 'BlueRidge Pumps' (approved vocabulary)"], "change is recorded as a warning")
    apply_brand_aliases(product, {"blueridge": "BlueRidge Pumps"})
    check(len(product.quality.warnings) == 1, "idempotent")
    other = Product()
    other.identity.brand_name = "Kestrel"
    apply_brand_aliases(other, {"blueridge": "BlueRidge Pumps"})
    check(other.identity.brand_name == "Kestrel" and not other.quality.warnings, "unrelated brands untouched")
    print("PASS alias application")


def _mongo_available() -> bool:
    from pymongo import MongoClient

    try:
        MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500).admin.command("ping")
        return True
    except Exception:  # noqa: BLE001
        return False


def test_api_loop() -> None:
    if not _mongo_available():
        print("SKIP vocabulary API loop (MongoDB not reachable)")
        return
    from fastapi.testclient import TestClient
    from pymongo import MongoClient

    from app.api.routes.pipeline import get_row_extractor
    from app.main import app

    def offline_extractor(row, mappings):  # type: ignore[no-untyped-def]
        product = Product()
        product.identity.manufacturer_part_number = str(row.get("Mfr Part #") or "") or None
        product.identity.brand_name = str(row.get("Brand Name") or "") or None
        product.identity.manufacturer_name = str(row.get("Manufacturer") or "") or None
        product.identity.product_name = str(row.get("Item Description") or "") or None
        product.attributes = [ProductAttribute(label="Max pressure", raw_value="150 psi", status=AttributeStatus.EXTRACTED)]
        return product

    MongoClient(settings.mongodb_uri).drop_database(TEST_DB)
    saved = (settings.mongodb_database, settings.auth_enabled)
    settings.mongodb_database, settings.auth_enabled = TEST_DB, False
    app.dependency_overrides[get_row_extractor] = lambda: offline_extractor
    upload = lambda: {"file": (SAMPLE_FILE.name, io.BytesIO(SAMPLE_FILE.read_bytes()), "text/csv")}  # noqa: E731
    try:
        with TestClient(app) as client:
            check(client.post("/api/pipeline/run", files=upload()).status_code == 200, "first run")
            found = client.get("/api/vocabulary/suggestions").json()
            blue = [s for s in found["brands"] if "BlueRidge Pumps" in s["variants"]]
            check(len(blue) == 1 and blue[0]["suggested"] == "BlueRidge Pumps" and blue[0]["pending_aliases"] == ["BlueRidge"], f"sample catalogue suggests BlueRidge -> BlueRidge Pumps: {found['brands']}")

            bad = client.post("/api/vocabulary/brands", json={"alias": "BlueRidge Pumps", "canonical": "BlueRidge Pumps"})
            check(bad.status_code == 422, "alias equal to canonical is rejected")
            approved = client.post("/api/vocabulary/brands", json={"alias": "BlueRidge", "canonical": "BlueRidge Pumps"})
            check(approved.status_code == 201 and approved.json()["products_updated"] == 1, f"approval updates the stored product: {approved.json()}")
            check([a["alias"] for a in client.get("/api/vocabulary/brands").json()] == ["BlueRidge"], "alias listed")
            after = client.get("/api/vocabulary/suggestions").json()
            check(not [s for s in after["brands"] if "BlueRidge Pumps" in s["variants"]], "approved suggestion disappears")

            check(client.post("/api/pipeline/run", files=upload()).status_code == 200, "second run")
            db = MongoClient(settings.mongodb_uri)[TEST_DB]
            brands = {d["identity"]["brand_name"] for d in db["products"].find({"identity.manufacturer_name": "BlueRidge Pumps"})}
            check(brands == {"BlueRidge Pumps"}, f"every BlueRidge product now carries the canonical brand: {brands}")
            noted = db["products"].count_documents({"quality.warnings": {"$regex": "standardized to 'BlueRidge Pumps'"}})
            check(noted == 2, f"the stored product and the new run's product both record the change: {noted}")
    finally:
        settings.mongodb_database, settings.auth_enabled = saved
        app.dependency_overrides.clear()
        MongoClient(settings.mongodb_uri).drop_database(TEST_DB)
    print("PASS API loop: run -> suggestion -> approve -> stored products updated -> next run applies alias")


def main() -> None:
    test_labels()
    test_company_keys()
    test_suggestions()
    test_apply_aliases()
    test_api_loop()
    print("All vocabulary validation checks passed.")


if __name__ == "__main__":
    main()
