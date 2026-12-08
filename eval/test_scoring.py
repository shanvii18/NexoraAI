"""
Checks for eval/scoring.py. Runs offline in CI:

    python eval/test_scoring.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scoring import (  # noqa: E402
    canonical_key,
    parse_measure,
    percentile,
    score_attributes,
    score_identity,
    score_status,
    values_match,
)

GOLD_DIR = Path(__file__).resolve().parent / "gold"


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def test_canonical_keys() -> None:
    cases = {
        ("Rated Voltage", None): "voltage",
        ("Motor Output", "kW"): "power",
        ("Pressure Rating", "psi"): "pressure",
        ("Shipping Wt", "lb"): "weight",
        ("Hose ID", "in"): "size",
        ("Max temperature", "°C"): "temperature",
        ("Rating", "bar"): "pressure",  # label says nothing -> unit decides
        ("Material", None): None,
        ("Fluid", None): None,  # 'id' inside a word must not mean "inner diameter"
    }
    for (label, uom), expected in cases.items():
        got = canonical_key(label, uom)
        check(got == expected, f"{label!r}/{uom!r}: expected {expected}, got {got}")
    print("PASS  attribute labels map to canonical keys (label first, unit fallback)")


def test_value_matching() -> None:
    check(parse_measure("208-240 V") == ((208.0, 240.0), "v"), "range parsed")
    check(values_match("1.50 in", "1.5 in"), "numeric equality, not string equality")
    check(values_match("120 V", "120 v"), "unit case ignored")
    check(not values_match("120 V", "12 V"), "different number")
    check(not values_match("2 in", "2 mm"), "different unit")
    check(values_match("1 in", ["25 mm", "1 in"]), "any accepted answer")
    check(values_match("56C frame", "56c FRAME"), "text fallback")
    check(not values_match(None, "1 hp"), "missing prediction")
    print("PASS  values compared as numbers + unit, with accepted alternatives")


def test_attribute_scoring() -> None:
    gold = {"2": {"attributes": {"voltage": "120 V", "power": "1.5 hp", "weight": "38 lb"}}}
    product = {
        "attributes": [
            {"label": "Voltage", "normalized_value": "120 V", "uom": "V"},
            {"label": "Power", "normalized_value": "2 hp", "uom": "hp"},  # wrong value
            {"label": "Material", "value": "cast iron"},  # unscored extra
        ]
    }
    scores = score_attributes(gold, {"2": product}, normalized=True)
    check(scores["gold_attributes"] == 3 and scores["found_correct"] == 1, str(scores))
    check(scores["predicted_scored"] == 2 and scores["predicted_correct"] == 1, str(scores))
    check(scores["unscored_extras"] == 1, "extras reported, not penalised")
    check(scores["precision"] == 0.5 and scores["recall"] == 0.3333, str(scores))
    check(len(scores["errors"]) == 2, "power (wrong) and weight (missing) listed")
    print("PASS  attribute precision / recall / F1 with unscored extras")


def test_identity_and_hallucination() -> None:
    gold = {
        "2": {"identity": {"manufacturer_part_number": "A-1", "brand_name": "Acme",
                           "manufacturer_name": None}},
    }
    product = {"identity": {"manufacturer_part_number": "a-1 ", "brand_name": "Acme",
                            "manufacturer_name": "Acme Inc."}}
    scores = score_identity(gold, {"2": product})
    check(scores["fields"]["manufacturer_part_number"]["accuracy"] == 1.0, "case/space ignored")
    check(scores["hallucinated"] == 1 and scores["blank_fields_in_gold"] == 1, str(scores))
    check(scores["accuracy"] == 0.6667, "2 of 3 identity fields correct")
    print("PASS  identity accuracy and invented values for supplier blanks")


def test_status_and_routing() -> None:
    gold = {"2": {"status": "VALID"}, "3": {"status": "NEEDS_REVIEW"}, "4": {"status": "WARNING"}}
    scores = score_status(gold, {"2": "VALID", "3": "NEEDS_REVIEW", "4": "VALID"})
    check(scores["accuracy"] == 0.6667, str(scores))
    routing = scores["review_routing"]
    check(routing["should_flag"] == 2 and routing["flagged"] == 1, str(routing))
    check(routing["precision"] == 1.0 and routing["recall"] == 0.5, str(routing))
    print("PASS  status accuracy, confusion and review routing")


def test_gold_files_are_well_formed() -> None:
    files = sorted(GOLD_DIR.glob("*.gold.json"))
    check(len(files) >= 2, "development + held-out gold sets")
    root = GOLD_DIR.parents[1]
    for path in files:
        gold = json.loads(path.read_text(encoding="utf-8"))
        check((root / gold["file"]).exists(), f"{path.name}: data file exists")
        for row, entry in gold["rows"].items():
            check(int(row) >= 2, f"{path.name} row {row}: header is row 1")
            check(entry["status"] in {"VALID", "WARNING", "NEEDS_REVIEW"}, f"row {row} status")
            check(set(entry["identity"]) == {"manufacturer_part_number", "brand_name",
                                             "manufacturer_name"}, f"row {row} identity keys")
            check(int(row) not in gold["expected_skipped_rows"], "skipped rows are not labelled")
    print(f"PASS  {len(files)} gold files well formed")


def test_percentile() -> None:
    check(percentile([], 50) is None, "empty")
    check(percentile([1.0, 2.0, 3.0, 4.0], 50) == 2.0, "nearest-rank median")
    check(percentile([1.0, 2.0, 3.0, 4.0], 95) == 4.0, "p95")
    print("PASS  nearest-rank percentiles")


def main() -> None:
    test_canonical_keys()
    test_value_matching()
    test_attribute_scoring()
    test_identity_and_hallucination()
    test_status_and_routing()
    test_gold_files_are_well_formed()
    test_percentile()
    print("\nAll evaluation scoring checks passed.")


if __name__ == "__main__":
    main()
