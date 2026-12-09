"""
Turn a product record into a searchable document.

Each document has
    text      what keyword search and the embedding model read
    measures  numeric specs converted to one base unit per dimension, so a
              question like "under 30 kg" can be checked exactly against
              "38 lbs" (17.2 kg) instead of trusting text similarity
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.services.normalizer import _canonical_unit, _parse_number

# unit -> (dimension, factor to the base unit). Temperature is affine and is
# handled in to_base(). Length units are left out on purpose: "1/2 in" may be a
# pipe size, a diameter or a length, so a numeric filter on it would mislead.
UNIT_DIMENSIONS: dict[str, tuple[str, float]] = {
    "V": ("voltage", 1.0),
    "W": ("power", 0.001),
    "kW": ("power", 1.0),
    "hp": ("power", 0.7457),
    "kg": ("weight", 1.0),
    "lb": ("weight", 0.453592),
    "g": ("weight", 0.001),
    "psi": ("pressure", 1.0),
    "bar": ("pressure", 14.5038),
    "kPa": ("pressure", 0.145038),
    "°C": ("temperature", 1.0),
    "°F": ("temperature", 1.0),
    "GPM": ("flow", 3.78541),
    "L/min": ("flow", 1.0),
    "RPM": ("speed", 1.0),
    "dBA": ("noise", 1.0),
}

BASE_UNITS: dict[str, str] = {
    "voltage": "V",
    "power": "kW",
    "weight": "kg",
    "pressure": "psi",
    "temperature": "°C",
    "flow": "L/min",
    "speed": "RPM",
    "noise": "dBA",
}

_NUM = r"\d+(?:[.,]\d+)?(?:[\s-]\d+/\d+)?|\d+/\d+"
_RANGE = re.compile(rf"^\s*(?P<a>{_NUM})(?:\s*(?:-|–|to)\s*(?P<b>{_NUM}))?\s*$")


def to_base(value: float, unit: str) -> tuple[str, float] | None:
    """Convert a value in a canonical unit to (dimension, base value)."""
    entry = UNIT_DIMENSIONS.get(unit)
    if entry is None:
        return None
    dimension, factor = entry
    if unit == "°F":
        return dimension, (value - 32.0) * 5.0 / 9.0
    return dimension, value * factor


def parse_range(text: str | None) -> tuple[float, float] | None:
    """'400' -> (400, 400); '208-240' -> (208, 240); anything else -> None."""
    if not text:
        return None
    match = _RANGE.match(text.replace(",", ""))
    if not match:
        return None
    try:
        low = _parse_number(match.group("a"))
        high = _parse_number(match.group("b")) if match.group("b") else low
    except (ValueError, ZeroDivisionError):
        return None
    return (min(low, high), max(low, high))


@dataclass
class CatalogueDoc:
    """One product as the RAG layer sees it."""

    doc_id: str
    title: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    # dimension -> list of (low, high) in the base unit
    measures: dict[str, list[tuple[float, float]]] = field(default_factory=dict)


def _add_measure(
    measures: dict[str, list[tuple[float, float]]], value: str | float | None, unit: str | None
) -> str:
    """
    Record the value in base units. Returns a text note such as " (≈ 8.62 kg)"
    when the supplier's unit differs from the base unit, else "".

    The note exists because the answer model compared "19 lb" with "11.5 kg"
    wrongly in RAG evaluation run 1 (q14); showing one unit removes the need
    to convert in its head.
    """
    canonical = _canonical_unit(unit) if unit else None
    if canonical is None:
        return ""
    span = (float(value), float(value)) if isinstance(value, (int, float)) else parse_range(value)
    if span is None:
        return ""
    low = to_base(span[0], canonical)
    high = to_base(span[1], canonical)
    if low is None or high is None:
        return ""
    measures.setdefault(low[0], []).append((low[1], high[1]))
    base_unit = BASE_UNITS[low[0]]
    if canonical == base_unit:
        return ""
    shown = f"{low[1]:.3g}" if low[1] == high[1] else f"{low[1]:.3g}-{high[1]:.3g}"
    return f" (≈ {shown} {base_unit})"


def _clean(value: Any) -> str:
    return str(value).strip() if value not in (None, "") else ""


def product_to_doc(doc_id: str, product: dict[str, Any]) -> CatalogueDoc:
    """
    Build a CatalogueDoc from a product dict (Product/StoredProduct dumped with
    ``by_alias=True``). Only fields the pipeline produced are used; nothing is
    inferred here.
    """
    identity = product.get("identity") or {}
    classification = product.get("classification") or {}
    descriptions = product.get("descriptions") or {}
    features = product.get("features") or {}
    physical = product.get("physical_specifications") or {}
    source = product.get("source") or {}

    name = _clean(identity.get("product_name")) or _clean(descriptions.get("short_description"))
    part = _clean(identity.get("manufacturer_part_number"))
    brand = _clean(identity.get("brand_name"))
    maker = _clean(identity.get("manufacturer_name"))

    lines: list[str] = [name or "Unnamed product"]
    if brand:
        lines.append(f"Brand: {brand}")
    if maker:
        lines.append(f"Manufacturer: {maker}")
    if part:
        lines.append(f"Part number: {part}")
    category = _clean(classification.get("classpath")) or _clean(classification.get("department"))
    if category:
        lines.append(f"Category: {category}")
    for key in ("short_description", "long_description"):
        text = _clean(descriptions.get(key))
        if text and text != name:
            lines.append(text)

    measures: dict[str, list[tuple[float, float]]] = {}
    specs: list[str] = []
    for attribute in product.get("attributes") or []:
        label = _clean(attribute.get("label"))
        value = _clean(attribute.get("value"))
        unit = _clean(attribute.get("uom"))
        # The normalizer writes "120 V" into normalized_value and "120" into value.
        shown = _clean(attribute.get("normalized_value")) or (
            f"{value} {unit}".strip() if value else ""
        )
        if not label or not shown:
            continue
        note = _add_measure(measures, value or None, unit or None)
        specs.append(f"{label}: {shown}{note}")

    for dimension in ("weight", "length", "width", "height"):
        amount = physical.get(dimension)
        unit = physical.get(f"{dimension}_uom")
        if amount is None:
            continue
        note = _add_measure(measures, amount, unit)
        specs.append(f"{dimension.capitalize()}: {amount:g}{' ' + unit if unit else ''}{note}")

    if specs:
        lines.append("Specifications: " + "; ".join(specs))
    for key in ("features", "applications"):
        items = [_clean(i) for i in features.get(key) or [] if _clean(i)]
        if items:
            lines.append(f"{key.capitalize()}: " + "; ".join(items))

    status = (product.get("quality") or {}).get("validation_status")
    return CatalogueDoc(
        doc_id=doc_id,
        title=name or part or doc_id,
        text="\n".join(lines),
        metadata={
            "part_number": part or None,
            "brand": brand or None,
            "manufacturer": maker or None,
            "validation_status": status,
            "source_file": source.get("source_file"),
            "source_row": source.get("source_row"),
        },
        measures=measures,
    )
