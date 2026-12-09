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
