"""
Read numeric constraints out of a question.

    "Which pumps weigh under 30 kg?"      -> weight <  30 kg
    "motors rated above 1 kW"             -> power  >  1 kW
    "pumps that need 115 V or less"       -> voltage <= 115 V
    "a 5 HP air compressor"               -> power  == 5 hp (±2 %)

Why rules and not the LLM: text similarity cannot tell 38 lb from 30 kg, and
an LLM asked to compare numbers in a long context sometimes gets it wrong.
A regex is deterministic, free, unit-aware and testable. Questions it does not
understand simply get no filter and fall back to plain retrieval.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.rag.documents import BASE_UNITS, CatalogueDoc, to_base
from app.services.normalizer import _canonical_unit

Operator = Literal["lt", "le", "gt", "ge", "eq"]

EQ_TOLERANCE = 0.02  # "a 5 HP compressor" also matches 4.95 HP after unit conversion

_MEASURE = re.compile(r"(?<![\w.])(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>°?[a-zA-Z]+(?:/[a-zA-Z]+)?)")

_PREFIX: list[tuple[re.Pattern[str], Operator]] = [
    (re.compile(r"(?:at most|up to|no more than|not more than|maximum of|max\.?|<=)\s*$"), "le"),
    (re.compile(r"(?:at least|minimum of|min\.?|no less than|not less than|>=)\s*$"), "ge"),
    (
        re.compile(r"(?:under|below|less than|lower than|lighter than|smaller than|<)\s*$"),
        "lt",
    ),
    (
        re.compile(r"(?:over|above|more than|greater than|heavier than|higher than|exceeding|>)\s*$"),
        "gt",
    ),
]
_SUFFIX: list[tuple[re.Pattern[str], Operator]] = [
    (re.compile(r"^\s*(?:or less|or lower|or below|or under|and below|and under|max\b)"), "le"),
    (re.compile(r"^\s*(?:or more|or higher|or above|or over|and above|and up|plus\b|\+)"), "ge"),
]

_SYMBOLS = {"lt": "<", "le": "≤", "gt": ">", "ge": "≥", "eq": "="}


@dataclass(frozen=True)
class NumericFilter:
    """One constraint, stored in the dimension's base unit."""

    dimension: str
    op: Operator
    value: float  # in BASE_UNITS[dimension]
    text: str  # what the user wrote, e.g. "under 30 kg"

    def describe(self) -> str:
        unit = BASE_UNITS[self.dimension]
        return f"{self.dimension} {_SYMBOLS[self.op]} {self.value:g} {unit} (from '{self.text}')"

    def accepts(self, low: float, high: float) -> bool:
        """Does a spec spanning [low, high] satisfy this filter?"""
        if self.op == "lt":
            return high < self.value
        if self.op == "le":
            return high <= self.value + 1e-9
        if self.op == "gt":
            return low > self.value
        if self.op == "ge":
            return low >= self.value - 1e-9
        tolerance = abs(self.value) * EQ_TOLERANCE
        return low - tolerance <= self.value <= high + tolerance


def parse_filters(question: str) -> list[NumericFilter]:
    """All numeric constraints in the question (empty list if none)."""
    text = question.lower()
    filters: list[NumericFilter] = []
    for match in _MEASURE.finditer(text):
        unit = _canonical_unit(match.group("unit"))
        if unit is None:
            continue
        base = to_base(float(match.group("num")), unit)
        if base is None:
            continue
        before = text[max(0, match.start() - 30) : match.start()]
        after = text[match.end() : match.end() + 20]
        op: Operator = "eq"
        phrase = match.group(0)
        for pattern, operator in _PREFIX:
            found = pattern.search(before)
            if found:
                op, phrase = operator, f"{found.group(0).strip()} {phrase}"
                break
        else:
            for pattern, operator in _SUFFIX:
                found = pattern.match(after)
                if found:
                    op, phrase = operator, f"{phrase} {found.group(0).strip()}"
                    break
        filters.append(NumericFilter(base[0], op, round(base[1], 6), phrase.strip()))
    return filters


def strip_filters(question: str, filters: list[NumericFilter]) -> str:
    """
    The question without its constraint phrases ("Which pumps weigh under 30 kg?"
    -> "Which pumps weigh ?"), used as the search text: the filter already
    handles the numbers, and "30" or "kg" as keywords would only add noise.
    """
    text = question
    for constraint in filters:
        text = re.sub(re.escape(constraint.text), " ", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()


def doc_matches(doc: CatalogueDoc, filters: list[NumericFilter]) -> bool:
    """
    True when every filter is satisfied by at least one spec of the product.
    A product with no value for a filtered dimension does not match: we cannot
    claim a pump weighs under 30 kg if its weight is unknown.
    """
    for constraint in filters:
        spans = doc.measures.get(constraint.dimension, [])
        if not any(constraint.accepts(low, high) for low, high in spans):
            return False
    return True


# ----------------------------------------------------------------- superlatives

Order = Literal["asc", "desc"]

_DIMENSION_WORDS = {
    "voltage": "voltage",
    "power": "power",
    "pressure": "pressure",
    "temperature": "temperature",
    "flow": "flow",
    "speed": "speed",
    "rpm": "speed",
    "weight": "weight",
    "noise": "noise",
}
_FIXED_SUPERLATIVES: list[tuple[re.Pattern[str], str, Order]] = [
    (re.compile(r"\blightest\b"), "weight", "asc"),
    (re.compile(r"\bheaviest\b"), "weight", "desc"),
    (re.compile(r"\b(?:most powerful|strongest)\b"), "power", "desc"),
    (re.compile(r"\bleast powerful\b"), "power", "asc"),
    (re.compile(r"\bquietest\b"), "noise", "asc"),
    (re.compile(r"\bloudest\b"), "noise", "desc"),
    (re.compile(r"\bfastest\b"), "speed", "desc"),
    (re.compile(r"\bslowest\b"), "speed", "asc"),
]
_GENERIC_SUPERLATIVE = re.compile(
    r"\b(?P<word>highest|largest|biggest|greatest|maximum|lowest|smallest|minimum)\s+"
    r"(?:\w+\s+)?(?P<dim>" + "|".join(_DIMENSION_WORDS) + r")\b"
)


@dataclass(frozen=True)
class Ranking:
    """'lightest motor' -> sort candidates by weight, ascending, in code."""

    dimension: str
    order: Order
    text: str

    def describe(self) -> str:
        direction = "lowest first" if self.order == "asc" else "highest first"
        return f"sorted by {self.dimension} in {BASE_UNITS[self.dimension]}, {direction} (from '{self.text}')"


def parse_ranking(question: str) -> Ranking | None:
    """
    Superlatives ("lightest", "highest pressure rating") as a sort order.

    Added after RAG evaluation run 2: with the weights written in the
    context ("19 lb (≈ 8.62 kg)" and "11.5 kg"), the answer model still
    named the 11.5 kg motor as the lightest. Sorting is now done by code
    and the model only has to pick the first product of the right kind.
    """
    text = question.lower()
    for pattern, dimension, order in _FIXED_SUPERLATIVES:
        found = pattern.search(text)
        if found:
            return Ranking(dimension, order, found.group(0))
    found = _GENERIC_SUPERLATIVE.search(text)
    if found:
        order: Order = "desc" if found.group("word") in {"highest", "largest", "biggest", "greatest", "maximum"} else "asc"
        return Ranking(_DIMENSION_WORDS[found.group("dim")], order, found.group(0))
    return None


def ranking_value(doc: CatalogueDoc, ranking: Ranking) -> float | None:
    """The value a product is sorted by (its extreme in the asked direction)."""
    spans = doc.measures.get(ranking.dimension)
    if not spans:
        return None
    return min(low for low, _ in spans) if ranking.order == "asc" else max(high for _, high in spans)
