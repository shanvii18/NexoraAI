"""
Deterministic unit-of-measure (UOM) normalization.

Supplier files write the same fact many ways: "120 volts", "120V", "120 Volt".
This module turns an attribute's raw text into a canonical value + unit:

    "120 volts"      -> value "120",      uom "V",   normalized "120 V"
    "3 horsepower"   -> value "3",        uom "hp",  normalized "3 hp"
    "1-1/2 in"       -> value "1.5",      uom "in",  normalized "1.5 in"
    "208-240 V"      -> value "208-240",  uom "V",   normalized "208-240 V"

It runs offline with no AI: the LLM extracts, rules normalize. Rules are
predictable, testable and free, and they never invent values — text that
does not match a known unit is left as-is and flagged for review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from app.models.product import Product, ProductAttribute

# Canonical unit -> spellings seen in supplier data (lower-case, no dots).
UNIT_ALIASES: dict[str, tuple[str, ...]] = {
    # electrical
    "V": ("v", "volt", "volts", "vac", "vdc"),
    "A": ("a", "amp", "amps", "ampere", "amperes"),
    "W": ("w", "watt", "watts"),
    "kW": ("kw", "kilowatt", "kilowatts"),
    "hp": ("hp", "horsepower", "horse power"),
    "Hz": ("hz", "hertz"),
    "RPM": ("rpm", "r/min"),
    # pressure
    "psi": ("psi", "psig", "lb/in2", "psi wog", "wog"),
    "bar": ("bar",),
    "kPa": ("kpa",),
    # length
    "in": ("in", "inch", "inches", '"', "in."),
    "mm": ("mm", "millimeter", "millimeters", "millimetre", "millimetres"),
    "cm": ("cm",),
    "ft": ("ft", "foot", "feet", "'"),
    # mass
    "lb": ("lb", "lbs", "pound", "pounds"),
    "kg": ("kg", "kgs", "kilogram", "kilograms"),
    "g": ("g", "gram", "grams"),
    # sound / temperature / flow
    "dBA": ("dba", "db(a)"),
    "°F": ("°f", "f", "deg f", "degf"),
    "°C": ("°c", "c", "deg c", "degc"),
    "GPM": ("gpm", "gal/min"),
    "L/min": ("l/min", "lpm"),
}

_ALIAS_TO_UNIT: dict[str, str] = {
    alias: unit for unit, aliases in UNIT_ALIASES.items() for alias in aliases
}

# Attribute label keywords -> units that make sense for that attribute.
# Used to reject nonsense like "Voltage: 3 in".
EXPECTED_UNITS: dict[str, frozenset[str]] = {
    "voltage": frozenset({"V"}),
    "power": frozenset({"hp", "kW", "W"}),
    "horsepower": frozenset({"hp"}),
    "pressure": frozenset({"psi", "bar", "kPa"}),
    "weight": frozenset({"lb", "kg", "g"}),
    "size": frozenset({"in", "mm", "cm", "ft"}),
    "diameter": frozenset({"in", "mm", "cm"}),
    "length": frozenset({"in", "mm", "cm", "ft"}),
    "current": frozenset({"A"}),
    "frequency": frozenset({"Hz"}),
    "speed": frozenset({"RPM"}),
    "noise": frozenset({"dBA"}),
    "temp": frozenset({"°C", "°F"}),  # also matches "temperature"
    "flow": frozenset({"GPM", "L/min"}),
}

# Units allowed in the schema's dedicated physical_specifications block.
PHYSICAL_EXPECTED_UNITS: dict[str, frozenset[str]] = {
    "length": frozenset({"in", "mm", "cm", "ft"}),
    "width": frozenset({"in", "mm", "cm", "ft"}),
    "height": frozenset({"in", "mm", "cm", "ft"}),
    "weight": frozenset({"lb", "kg", "g"}),
}

# number: 1.5 | 1,200 | 1-1/2 | 3/4 | 1 1/2 ; optional range "208-240"
_NUMBER = r"(?:\d+[\s-]\d+/\d+|\d+/\d+|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_PATTERN = re.compile(
    rf"^\s*(?P<num>{_NUMBER})(?:\s*(?:-|–|to)\s*(?P<num2>{_NUMBER}))?\s*(?P<unit>[^\d\s][^\d]*?)?\s*$",
    re.IGNORECASE,
)
_EMBEDDED = re.compile(
    rf"(?P<num>{_NUMBER})(?:\s*(?:-|–|to)\s*{_NUMBER})?\s*(?P<unit>[a-zA-Z°\"']+(?:/[a-zA-Z]+)?)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NormalizedValue:
    """Result of normalizing one raw value."""

    value: str
    uom: str | None
    normalized: str
    recognized: bool  # True when the unit is known (or the value is unitless numeric)


def _parse_number(text: str) -> float:
    """Parse '1-1/2', '1 1/2', '3/4', '1,200', '2.5' into a float."""
    text = text.replace(",", "").strip()
    mixed = re.fullmatch(r"(\d+)[\s-](\d+/\d+)", text)
    if mixed:
        return float(int(mixed.group(1)) + Fraction(mixed.group(2)))
    if "/" in text:
        return float(Fraction(text))
    return float(text)


def _format_number(value: float) -> str:
    """1.5 -> '1.5', 2.0 -> '2', 0.333333 -> '0.333'."""
    return f"{value:.3f}".rstrip("0").rstrip(".")


def _canonical_unit(raw_unit: str | None) -> str | None:
    if not raw_unit:
        return None
    key = raw_unit.strip().lower().rstrip(".").strip()
    if key in _ALIAS_TO_UNIT:
        return _ALIAS_TO_UNIT[key]
    compact = key.replace(" ", "")
    if compact in _ALIAS_TO_UNIT:
        return _ALIAS_TO_UNIT[compact]
    # Tolerate trailing qualifiers ("psi wog", "hp tefc", "v single phase"), but
    # never read a lone letter out of a phrase ("56C frame" is a frame code,
    # not 56 °C) — except "v", which suppliers write as "230V single phase".
    first = key.split()[0] if key.split() else key
    if len(first) > 1 or first == "v":
        return _ALIAS_TO_UNIT.get(first)
    return None


def normalize_value(raw: str | None) -> NormalizedValue | None:
    """
    Normalize a single raw measurement string.

    Returns None for empty input. Non-measurement text (e.g. "Stainless steel")
    comes back unchanged with ``recognized=False``.
    """
    if raw is None or not str(raw).strip():
        return None
    text = str(raw).strip()
    match = _PATTERN.match(text)
    if not match:
        # Fallback for sentences like "Rated voltage: 120 volts" — accept only
        # a number followed by a *known* unit, so we never guess.
        for candidate in _EMBEDDED.finditer(text):
            if _canonical_unit(candidate.group("unit")):
                match = _PATTERN.match(candidate.group(0))
                if match:
                    break
        if not match:
            return NormalizedValue(value=text, uom=None, normalized=text, recognized=False)

    try:
        low = _format_number(_parse_number(match.group("num")))
        high = match.group("num2")
        value = f"{low}-{_format_number(_parse_number(high))}" if high else low
    except (ValueError, ZeroDivisionError):
        return NormalizedValue(value=text, uom=None, normalized=text, recognized=False)

    raw_unit = match.group("unit")
    unit = _canonical_unit(raw_unit)
    if raw_unit and unit is None:
        # A unit is present but we don't know it: keep the text, flag it.
        return NormalizedValue(value=value, uom=None, normalized=text, recognized=False)
    normalized = f"{value} {unit}" if unit else value
    return NormalizedValue(value=value, uom=unit, normalized=normalized, recognized=True)


def _expected_units(label: str | None) -> frozenset[str] | None:
    if not label:
        return None
    lowered = label.lower()
    for keyword, units in EXPECTED_UNITS.items():
        if keyword in lowered:
            return units
    return None


def normalize_attribute(attribute: ProductAttribute) -> ProductAttribute:
    """
    Fill ``value``, ``uom``, ``normalized_value``, ``is_valid`` and
    ``validation_messages`` on one attribute from its raw text.
    """
    source = attribute.raw_value or attribute.value
    result = normalize_value(source)
    if result is None:
        return attribute

    attribute.value = result.value
    attribute.normalized_value = result.normalized
    if result.uom:
        attribute.uom = result.uom

    messages = [m for m in attribute.validation_messages if not m.startswith("UOM:")]
    expected = _expected_units(attribute.label)
    if expected and result.uom and result.uom not in expected:
        attribute.is_valid = False
        messages.append(
            f"UOM: '{result.uom}' is not a valid unit for {attribute.label} "
            f"(expected {', '.join(sorted(expected))})"
        )
    elif expected and not result.recognized:
        attribute.is_valid = False
        messages.append(f"UOM: could not recognise a unit in '{source}'")
    elif expected and result.recognized and not result.uom:
        attribute.is_valid = False
        messages.append(f"UOM: '{source}' has no unit (expected {', '.join(sorted(expected))})")
    else:
        attribute.is_valid = True if result.recognized else attribute.is_valid
    attribute.validation_messages = messages
    return attribute


def normalize_physical_specifications(product: Product) -> Product:
    """
    Canonicalize the units of length / width / height / weight in place
    ("lbs" -> "lb", "Kilograms" -> "kg"). Unknown units are left unchanged;
    :func:`physical_unit_warnings` reports them.
    """
    specs = product.physical_specifications
    for dimension, allowed in PHYSICAL_EXPECTED_UNITS.items():
        unit = _canonical_unit(getattr(specs, f"{dimension}_uom"))
        if unit in allowed:
            setattr(specs, f"{dimension}_uom", unit)
    return product


def physical_unit_warnings(product: Product) -> list[str]:
    """Warnings for physical specifications whose unit is missing or wrong."""
    specs = product.physical_specifications
    warnings: list[str] = []
    for dimension, allowed in PHYSICAL_EXPECTED_UNITS.items():
        value = getattr(specs, dimension)
        unit = getattr(specs, f"{dimension}_uom")
        if value is None:
            continue
        expected = ", ".join(sorted(allowed))
        if not unit:
            warnings.append(f"{dimension.title()}: {value:g} has no unit (expected {expected})")
        elif unit not in allowed:
            warnings.append(
                f"{dimension.title()}: '{unit}' is not a valid unit for {dimension} "
                f"(expected {expected})"
            )
    return warnings


def normalize_product(product: Product) -> Product:
    """Normalize every attribute and the physical specifications in place."""
    for attribute in product.attributes:
        normalize_attribute(attribute)
    return normalize_physical_specifications(product)
