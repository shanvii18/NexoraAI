"""
Score NEXORA products against hand-labelled gold data.

Pure functions only (no network, no database), so the scoring rules can be
unit-tested and re-applied to saved predictions without calling Gemini.

Metrics
-------
* Identity fields: exact match after case/space normalisation. A value the
  model filled in where the supplier left it blank counts as *hallucinated*.
* Attributes (including weight / dimensions from ``physical_specifications``):
  each predicted attribute is mapped to a canonical key
  (voltage, power, size, ...) from its label, or from its unit when the label
  says nothing. Then:
    - recall    = gold attributes found with the right value / gold attributes
    - precision = predicted attributes with the right value / predicted
                  attributes whose key is labelled for that row
  Predicted attributes whose key is not labelled for the row (e.g. "material")
  are reported as ``unscored_extras``; they are neither right nor wrong.
* Status: validation status vs the gold status, plus how well the system
  routes rows to human review (anything not VALID counts as "flagged").
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

IDENTITY_FIELDS = ("manufacturer_part_number", "brand_name", "manufacturer_name")

# Label keywords -> canonical attribute key. Checked in order; first hit wins.
_LABEL_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("temperature", ("temp",)),
    ("speed", ("speed", "rpm")),
    ("flow", ("flow",)),
    ("noise", ("noise", "sound")),
    ("voltage", ("volt",)),
    ("power", ("power", "horsepower", "output", "wattage")),
    ("pressure", ("pressure", "psi", "wog")),
    ("weight", ("weight", "mass")),
    ("length", ("length",)),
    ("size", ("size", "diameter", "port", "connection", "dial", "bore", "frame", "nominal")),
]
# Whole-word label tokens (too short to search for as substrings).
_LABEL_TOKENS: dict[str, str] = {"wt": "weight", "id": "size", "od": "size", "hp": "power"}
# Fallback when the label is uninformative: canonical unit -> key.
_UNIT_KEYS: dict[str, str] = {
    "v": "voltage",
    "hp": "power",
    "kw": "power",
    "w": "power",
    "psi": "pressure",
    "bar": "pressure",
    "kpa": "pressure",
    "lb": "weight",
    "kg": "weight",
    "g": "weight",
    "gpm": "flow",
    "l/min": "flow",
    "rpm": "speed",
    "°c": "temperature",
    "°f": "temperature",
    "dba": "noise",
    "mm": "size",
    "cm": "size",
    "in": "size",
    "ft": "length",
}

_MEASURE = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)(?:\s*(?:-|–|to)\s*(-?\d+(?:\.\d+)?))?\s*(.*?)\s*$",
    re.IGNORECASE,
)


def norm_text(value: Any) -> str | None:
    """Casefold, collapse spaces, drop a trailing full stop. Empty -> None."""
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip().rstrip(".").casefold()
    return text or None


def canonical_key(label: str | None, uom: str | None = None) -> str | None:
    """Map an attribute label (or, failing that, its unit) to a canonical key."""
    text = norm_text(label) or ""
    for key, words in _LABEL_KEYWORDS:
        if any(word in text for word in words):
            return key
    for token in re.findall(r"[a-z]+", text):
        if token in _LABEL_TOKENS:
            return _LABEL_TOKENS[token]
    return _UNIT_KEYS.get(norm_text(uom) or "")


def parse_measure(text: str | None) -> tuple[tuple[float, ...], str] | None:
    """'1.5 in' -> ((1.5,), 'in'); '208-240 V' -> ((208.0, 240.0), 'v'); text -> None."""
    if not text:
        return None
    match = _MEASURE.match(str(text))
    if not match:
        return None
    numbers = tuple(float(n) for n in match.group(1, 2) if n is not None)
    return numbers, (norm_text(match.group(3)) or "")


def values_match(predicted: str | None, gold: str | list[str]) -> bool:
    """True when ``predicted`` equals any accepted gold answer (numbers + unit)."""
    answers = gold if isinstance(gold, list) else [gold]
    pred = parse_measure(predicted)
    for answer in answers:
        expected = parse_measure(answer)
        if pred and expected:
            same_numbers = len(pred[0]) == len(expected[0]) and all(
                abs(a - b) <= 1e-6 * max(1.0, abs(b)) for a, b in zip(pred[0], expected[0])
            )
            if same_numbers and pred[1] == expected[1]:
                return True
        elif norm_text(predicted) == norm_text(answer):
            return True
    return False


def attribute_text(attribute: Mapping[str, Any], *, normalized: bool) -> str | None:
    """The value a consumer would see: normalized form, or the model's own text."""
    if normalized and attribute.get("normalized_value"):
        return str(attribute["normalized_value"])
    value, uom = attribute.get("value"), attribute.get("uom")
    if value not in (None, ""):
        text = str(value)
        if uom and not text.casefold().endswith(str(uom).casefold()):
            text = f"{text} {uom}"
        return text
    raw = attribute.get("raw_value")
    return str(raw) if raw not in (None, "") else None


PHYSICAL_DIMENSIONS = ("weight", "length", "width", "height")


def product_attributes(product: Mapping[str, Any]) -> list[dict[str, Any]]:
    """
    The product's attributes plus its ``physical_specifications`` block as
    pseudo-attributes. The schema has a dedicated place for weight and
    dimensions, and the model often (correctly) puts them there.
    """
    attributes = [dict(a) for a in product.get("attributes", [])]
    specs = product.get("physical_specifications") or {}
    for dimension in PHYSICAL_DIMENSIONS:
        value = specs.get(dimension)
        if value is None:
            continue
        unit = specs.get(f"{dimension}_uom")
        text = f"{float(value):g}"
        attributes.append(
            {
                "label": dimension,
                "value": text,
                "uom": unit,
                "normalized_value": f"{text} {unit}" if unit else text,
            }
        )
    return attributes


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _f1(precision: float | None, recall: float | None) -> float | None:
    if not precision or not recall:
        return 0.0 if precision is not None and recall is not None else None
    return round(2 * precision * recall / (precision + recall), 4)


def score_attributes(
    gold_rows: Mapping[str, Mapping[str, Any]],
    products: Mapping[str, Mapping[str, Any]],
    *,
    normalized: bool,
) -> dict[str, Any]:
    """Attribute precision / recall / F1 over rows that produced a product."""
    gold_total = found = predicted_scored = predicted_correct = extras = 0
    per_key: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # key -> [found, total]
    errors: list[dict[str, Any]] = []
    for row, gold in gold_rows.items():
        product = products.get(row)
        if product is None:
            continue
        gold_attrs: Mapping[str, Any] = gold.get("attributes", {})
        by_key: dict[str, list[str | None]] = defaultdict(list)
        for attribute in product_attributes(product):
            key = canonical_key(attribute.get("label"), attribute.get("uom"))
            text = attribute_text(attribute, normalized=normalized)
            if key in gold_attrs:
                predicted_scored += 1
                if values_match(text, gold_attrs[key]):
                    predicted_correct += 1
                by_key[key].append(text)
            else:
                extras += 1
        for key, expected in gold_attrs.items():
            gold_total += 1
            per_key[key][1] += 1
            if any(values_match(text, expected) for text in by_key.get(key, [])):
                found += 1
                per_key[key][0] += 1
            else:
                errors.append(
                    {"row": int(row), "attribute": key, "expected": expected,
                     "predicted": by_key.get(key) or None}
                )
    precision = _ratio(predicted_correct, predicted_scored)
    recall = _ratio(found, gold_total)
    return {
        "gold_attributes": gold_total,
        "found_correct": found,
        "predicted_scored": predicted_scored,
        "predicted_correct": predicted_correct,
        "unscored_extras": extras,
        "precision": precision,
        "recall": recall,
        "f1": _f1(precision, recall),
        "recall_by_attribute": {
            key: {"found": hit, "total": total, "recall": _ratio(hit, total)}
            for key, (hit, total) in sorted(per_key.items())
        },
        "errors": errors,
    }


def score_identity(
    gold_rows: Mapping[str, Mapping[str, Any]], products: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Per-field exact-match accuracy and hallucination of blank identity fields."""
    fields: dict[str, dict[str, Any]] = {}
    blanks = invented = 0
    errors: list[dict[str, Any]] = []
    for field in IDENTITY_FIELDS:
        correct = total = 0
        for row, gold in gold_rows.items():
            product = products.get(row)
            if product is None:
                continue
            expected = norm_text(gold["identity"].get(field))
            predicted = norm_text((product.get("identity") or {}).get(field))
            total += 1
            if expected == predicted:
                correct += 1
            else:
                errors.append({"row": int(row), "field": field,
                               "expected": gold["identity"].get(field),
                               "predicted": (product.get("identity") or {}).get(field)})
            if expected is None:
                blanks += 1
                if predicted is not None:
                    invented += 1
        fields[field] = {"correct": correct, "total": total, "accuracy": _ratio(correct, total)}
    all_correct = sum(f["correct"] for f in fields.values())
    all_total = sum(f["total"] for f in fields.values())
    return {
        "fields": fields,
        "accuracy": _ratio(all_correct, all_total),
        "blank_fields_in_gold": blanks,
        "hallucinated": invented,
        "hallucination_rate": _ratio(invented, blanks),
        "errors": errors,
    }


def score_status(
    gold_rows: Mapping[str, Mapping[str, Any]], statuses: Mapping[str, str | None]
) -> dict[str, Any]:
    """Status accuracy, confusion matrix and human-review routing quality."""
    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    correct = total = true_flag = flagged = should_flag = 0
    errors: list[dict[str, Any]] = []
    for row, gold in gold_rows.items():
        if row not in statuses:
            continue
        expected, predicted = gold["status"], statuses[row] or "NONE"
        confusion[expected][predicted] += 1
        total += 1
        correct += expected == predicted
        if expected != predicted:
            errors.append({"row": int(row), "expected": expected, "predicted": predicted})
        gold_flag, pred_flag = expected != "VALID", predicted != "VALID"
        should_flag += gold_flag
        flagged += pred_flag
        true_flag += gold_flag and pred_flag
    return {
        "accuracy": _ratio(correct, total),
        "correct": correct,
        "rows": total,
        "confusion": {gold: dict(preds) for gold, preds in sorted(confusion.items())},
        "review_routing": {
            "should_flag": should_flag,
            "flagged": flagged,
            "true_flagged": true_flag,
            "precision": _ratio(true_flag, flagged),
            "recall": _ratio(true_flag, should_flag),
        },
        "errors": errors,
    }


def percentile(values: Iterable[float], pct: float) -> float | None:
    """Nearest-rank percentile; None for no data."""
    ordered = sorted(values)
    if not ordered:
        return None
    rank = max(1, round(pct / 100 * len(ordered)))
    return round(ordered[min(rank, len(ordered)) - 1], 3)


def merge_counts(parts: list[dict[str, Any]], numerator: str, denominator: str) -> float | None:
    """Micro-average a ratio across datasets from its raw counts."""
    return _ratio(sum(p[numerator] for p in parts), sum(p[denominator] for p in parts))
