"""
Deterministic supplier column mapping.

Maps raw catalogue headers to normalized NEXORA Product fields using exact
matches and a curated alias dictionary. Uncertain headers are marked
AMBIGUOUS or UNMAPPED rather than guessed.
"""

from __future__ import annotations

import re

from app.models.mapping import ColumnMappingResult, MappingType

# Supported deterministic target fields on the normalized Product schema.
TARGET_FIELDS: frozenset[str] = frozenset(
    {
        # Identity
        "manufacturer_name",
        "brand_name",
        "manufacturer_part_number",
        "product_name",
        "trade_name",
        # Descriptions
        "mobile_description",
        "invoice_description",
        "short_description",
        "long_description",
        "retail_description",
        "marketing_description",
        # Identifiers
        "upc",
        "ean",
        "gtin",
        "part_number",
        # Classification
        "department",
        "class",
        "fine",
        "classpath",
        "unspsc",
    }
)

# Curated aliases: normalized header -> target field.
# Generic or ambiguous headers intentionally omitted (handled separately).
ALIAS_MAP: dict[str, str] = {
    # MPN / manufacturer part number (specific aliases only)
    "mpn": "manufacturer_part_number",
    "manufacturer part number": "manufacturer_part_number",
    "manufacturer part no": "manufacturer_part_number",
    "mfr part number": "manufacturer_part_number",
    "mfr part no": "manufacturer_part_number",
    "mfr part #": "manufacturer_part_number",
    "manufacturer pn": "manufacturer_part_number",
    "manufacturer part #": "manufacturer_part_number",
    # Brand
    "brand": "brand_name",
    "brand name": "brand_name",
    "manufacturer brand": "brand_name",
    "mfr name": "brand_name",
    # Manufacturer name
    "manufacturer": "manufacturer_name",
    "manufacturer name": "manufacturer_name",
    "mfr": "manufacturer_name",
    "supplier name": "manufacturer_name",
    "vendor name": "manufacturer_name",
    # Product name
    "product name": "product_name",
    "item name": "product_name",
    "product title": "product_name",
    "title": "product_name",
    "item title": "product_name",
    # Trade name
    "trade name": "trade_name",
    "trademark": "trade_name",
    "trademark name": "trade_name",
    # Descriptions
    "product description": "long_description",
    "long description": "long_description",
    "long desc": "long_description",
    "short description": "short_description",
    "short desc": "short_description",
    "mobile description": "mobile_description",
    "invoice description": "invoice_description",
    "retail description": "retail_description",
    "marketing description": "marketing_description",
    # Identifiers
    "upc": "upc",
    "upc code": "upc",
    "universal product code": "upc",
    "ean": "ean",
    "ean code": "ean",
    "gtin": "gtin",
    "gtin 12": "gtin",
    "gtin 13": "gtin",
    "gtin 14": "gtin",
    "gtin12": "gtin",
    "gtin13": "gtin",
    "gtin14": "gtin",
    # Classification
    "department": "department",
    "dept": "department",
    "product department": "department",
    "class": "class",
    "product class": "class",
    "fine": "fine",
    "fine class": "fine",
    "classpath": "classpath",
    "class path": "classpath",
    "classification path": "classpath",
    "unspsc": "unspsc",
    "unspsc code": "unspsc",
}

# Headers that could map to more than one target field.
AMBIGUOUS_MAP: dict[str, tuple[str, ...]] = {
    "part number": ("manufacturer_part_number", "part_number"),
    "part no": ("manufacturer_part_number", "part_number"),
    "part #": ("manufacturer_part_number", "part_number"),
    "part num": ("manufacturer_part_number", "part_number"),
    "pn": ("manufacturer_part_number", "part_number"),
    "description": (
        "short_description",
        "long_description",
        "invoice_description",
        "retail_description",
    ),
    "desc": ("short_description", "long_description"),
    "name": ("product_name", "brand_name", "manufacturer_name"),
    "item": ("product_name", "trade_name"),
}

# Normalized headers treated as technical attributes (not product-field mappings).
TECHNICAL_ATTRIBUTE_HEADERS: frozenset[str] = frozenset(
    {
        "voltage",
        "horsepower",
        "hp",
        "length",
        "width",
        "height",
        "weight",
        "amperage",
        "amps",
        "current",
        "pressure",
        "temperature",
        "capacity",
        "flow rate",
        "rpm",
        "phase",
        "frequency",
        "material",
        "color",
        "finish",
    }
)

EXACT_REASON = "Exact normalized field match"
ALIAS_REASON = "Matched known supplier alias"
AMBIGUOUS_REASON = "Multiple normalized product fields are possible"
UNMAPPED_REASON = "No deterministic mapping found"
TECHNICAL_REASON = "Technical attribute; handled by attribute extraction stage"


def normalize_header(header: str) -> str:
    """
    Normalize a supplier header for deterministic comparison.

    - lowercase
    - trim whitespace
    - collapse repeated whitespace
    - treat underscores/hyphens as spaces
    - remove harmless punctuation (periods, commas, etc.)
    """
    text = header.strip().lower()
    text = re.sub(r"[_\-]+", " ", text)
    text = re.sub(r"[.,;:()]+", " ", text)
    text = re.sub(r"\s+#", " #", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _target_to_normalized_name(target_field: str) -> str:
    """Convert a target field identifier to its normalized comparison form."""
    return normalize_header(target_field.replace("_", " "))


def _build_exact_lookup() -> dict[str, str]:
    """Map normalized target display names to target fields for EXACT matches."""
    lookup: dict[str, str] = {}
    for target in TARGET_FIELDS:
        normalized = _target_to_normalized_name(target)
        lookup[normalized] = target
    return lookup


EXACT_LOOKUP = _build_exact_lookup()


def _map_single_column(source_column: str) -> ColumnMappingResult:
    """Map one supplier column header to a mapping result."""
    normalized = normalize_header(source_column)

    if not normalized:
        return ColumnMappingResult(
            source_column=source_column,
            target_field=None,
            mapping_type=MappingType.UNMAPPED,
            confidence=0.0,
            reason=UNMAPPED_REASON,
        )

    # Ambiguous headers take precedence over coincidental exact target-name matches
    # (e.g. "Part Number" could mean MPN or a generic part_number field).
    ambiguous_targets = AMBIGUOUS_MAP.get(normalized)
    if ambiguous_targets is not None:
        candidates = ", ".join(ambiguous_targets)
        return ColumnMappingResult(
            source_column=source_column,
            target_field=None,
            mapping_type=MappingType.AMBIGUOUS,
            confidence=0.5,
            reason=f"{AMBIGUOUS_REASON}: {candidates}",
        )

    exact_target = EXACT_LOOKUP.get(normalized)
    if exact_target is not None:
        return ColumnMappingResult(
            source_column=source_column,
            target_field=exact_target,
            mapping_type=MappingType.EXACT,
            confidence=1.0,
            reason=EXACT_REASON,
        )

    alias_target = ALIAS_MAP.get(normalized)
    if alias_target is not None:
        return ColumnMappingResult(
            source_column=source_column,
            target_field=alias_target,
            mapping_type=MappingType.ALIAS,
            confidence=1.0,
            reason=ALIAS_REASON,
        )

    if normalized in TECHNICAL_ATTRIBUTE_HEADERS:
        return ColumnMappingResult(
            source_column=source_column,
            target_field=None,
            mapping_type=MappingType.UNMAPPED,
            confidence=0.0,
            reason=TECHNICAL_REASON,
        )

    return ColumnMappingResult(
        source_column=source_column,
        target_field=None,
        mapping_type=MappingType.UNMAPPED,
        confidence=0.0,
        reason=UNMAPPED_REASON,
    )


def map_columns(columns: list[str]) -> list[ColumnMappingResult]:
    """
    Map supplier column headers to normalized NEXORA product fields.

    Priority:
        1. EXACT
        2. ALIAS
        3. AMBIGUOUS
        4. UNMAPPED
    """
    return [_map_single_column(column) for column in columns]
