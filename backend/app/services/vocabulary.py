"""
Controlled vocabulary for attribute labels and company names.

Suppliers and the LLM write the same thing several ways: "Max pressure" and
"Maximum Pressure", "BlueRidge" and "BlueRidge Pumps". Two kinds of rule:

- **Labels** are standardized automatically: abbreviations are expanded and a
  small synonym table is applied (``canonical_label``). This is low risk (it
  does not change any value) and makes per-attribute reporting add up. The
  original label is kept on the product as evidence.
- **Brand names** are identity data, so they are never merged automatically.
  ``brand_merge_suggestions`` proposes merges (same manufacturer, one name
  extends the other, or they differ only in case / punctuation / legal
  suffix); a reviewer approves an alias, and only approved aliases are applied
  (``apply_brand_aliases``), with a warning on the product.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from app.models.product import Product

# ---------------------------------------------------------------- labels

ABBREVIATIONS: dict[str, str] = {
    "max": "maximum",
    "min": "minimum",
    "temp": "temperature",
    "dia": "diameter",
    "diam": "diameter",
    "wt": "weight",
    "len": "length",
    "qty": "quantity",
    "no": "number",
    "num": "number",
    "approx": "approximate",
    "op": "operating",
    "freq": "frequency",
}

# Whole-label synonyms, applied after abbreviations are expanded.
SYNONYMS: dict[str, str] = {
    "power rating": "power",
    "rated power": "power",
    "motor power": "power",
    "supply voltage": "voltage",
    "rated voltage": "voltage",
    "input voltage": "voltage",
    "operating voltage": "voltage",
    "poles": "number of poles",
    "number of pole": "number of poles",
    "maximum operating pressure": "maximum pressure",
    "maximum working pressure": "maximum pressure",
    "maximum operating temperature": "maximum temperature",
    "rpm": "speed",
}

ACRONYMS = {"wog", "rpm", "ac", "dc", "npt", "uv", "led", "ip", "nema", "psi", "id", "od", "hp", "kw"}
_WORD = re.compile(r"[a-z0-9]+")


def label_key(label: str | None) -> str | None:
    """Lower-case words with abbreviations expanded and synonyms applied."""
    if not label:
        return None
    words = [ABBREVIATIONS.get(word, word) for word in _WORD.findall(label.lower())]
    if not words:
        return None
    key = " ".join(words)
    return SYNONYMS.get(key, key)


def canonical_label(label: str | None) -> str | None:
    """Display form of :func:`label_key`: "max pressure" -> "Maximum Pressure"."""
    key = label_key(label)
    if key is None:
        return None
    return " ".join(word.upper() if word in ACRONYMS else word.capitalize() for word in key.split())


# ---------------------------------------------------------------- companies

LEGAL_SUFFIXES = {"inc", "llc", "ltd", "limited", "co", "corp", "corporation", "company", "gmbh", "plc", "pvt", "sa", "ag"}


def company_key(name: str | None) -> str | None:
    """Comparison key: case, punctuation and legal suffixes ignored."""
    if not name:
        return None
    words = _WORD.findall(name.lower())
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words) or None


@dataclass
class BrandSuggestion:
    """A proposed merge of brand spellings into one canonical name."""

    variants: list[str]
    suggested: str
    manufacturer: str | None
    products: int
    reason: str
    counts: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "variants": self.variants,
            "suggested": self.suggested,
            "manufacturer": self.manufacturer,
            "products": self.products,
            "counts": self.counts,
            "reason": self.reason,
        }


def _extends(short: str, long: str) -> bool:
    """True when the words of ``short`` are the leading words of ``long``."""
    a, b = short.split(), long.split()
    return len(a) < len(b) and b[: len(a)] == a


def _pick(variants: Counter[str], manufacturer: str | None) -> str:
    """Prefer the spelling that equals the manufacturer, then the most used, then the longest."""
    if manufacturer:
        for variant in variants:
            if company_key(variant) == company_key(manufacturer):
                return variant
    return max(variants, key=lambda v: (variants[v], len(v), v))


def brand_merge_suggestions(products: Iterable[Mapping[str, Any]]) -> list[BrandSuggestion]:
    """
    Propose brand merges from stored product documents.

    Within one manufacturer: brands that differ only in case / punctuation /
    legal suffix, or where one name's words start the other ("BlueRidge" and
    "BlueRidge Pumps"). Across manufacturers only exact-key duplicates are
    suggested, because a shared first word alone is too weak a signal.
    """
    by_manufacturer: dict[str | None, Counter[str]] = defaultdict(Counter)
    manufacturer_names: dict[str | None, Counter[str]] = defaultdict(Counter)
    for product in products:
        identity = product.get("identity") or {}
        brand = (identity.get("brand_name") or "").strip()
        if not brand:
            continue
        manufacturer = (identity.get("manufacturer_name") or "").strip() or None
        key = company_key(manufacturer)
        by_manufacturer[key][brand] += 1
        if manufacturer:
            manufacturer_names[key][manufacturer] += 1

    suggestions: list[BrandSuggestion] = []
    for mkey, brands in by_manufacturer.items():
        manufacturer = manufacturer_names[mkey].most_common(1)[0][0] if manufacturer_names[mkey] else None
        # Union brands that should merge (small groups, so pairwise is fine).
        groups: list[set[str]] = []
        for brand in brands:
            bkey = company_key(brand) or ""
            home = None
            for group in groups:
                for other in group:
                    okey = company_key(other) or ""
                    if bkey == okey or (mkey is not None and (_extends(bkey, okey) or _extends(okey, bkey))):
                        home = group
                        break
                if home:
                    break
            if home:
                home.add(brand)
            else:
                groups.append({brand})
        for group in groups:
            if len(group) < 2:
                continue
            counts = Counter({b: brands[b] for b in group})
            suggested = _pick(counts, manufacturer)
            keys = {company_key(b) for b in group}
            reason = (
                "same name apart from case, punctuation or a legal suffix"
                if len(keys) == 1
                else f"same manufacturer ({manufacturer}); one name extends the other"
            )
            suggestions.append(
                BrandSuggestion(
                    variants=sorted(group),
                    suggested=suggested,
                    manufacturer=manufacturer,
                    products=sum(counts.values()),
                    reason=reason,
                    counts=dict(sorted(counts.items())),
                )
            )
    return sorted(suggestions, key=lambda s: (-s.products, s.suggested))


def label_groups(products: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Attribute labels that standardize to the same canonical label (for display)."""
    spellings: dict[str, Counter[str]] = defaultdict(Counter)
    for product in products:
        for attribute in product.get("attributes") or []:
            label = (attribute.get("label") or "").strip()
            canonical = canonical_label(label)
            if canonical:
                spellings[canonical][label] += 1
    return [
        {"canonical": canonical, "variants": dict(sorted(counts.items())), "attributes": sum(counts.values())}
        for canonical, counts in sorted(spellings.items(), key=lambda kv: (-sum(kv[1].values()), kv[0]))
        if len(counts) > 1
    ]


def apply_brand_aliases(product: Product, aliases: Mapping[str, str]) -> Product:
    """
    Replace an approved brand alias by its canonical name, and say so.
    ``aliases`` maps ``company_key(alias)`` -> canonical display name.
    """
    brand = product.identity.brand_name
    canonical = aliases.get(company_key(brand) or "") if brand else None
    if canonical and canonical != brand:
        product.identity.brand_name = canonical
        note = f"Brand '{brand}' standardized to '{canonical}' (approved vocabulary)"
        if note not in product.quality.warnings:
            product.quality.warnings.append(note)
    return product
