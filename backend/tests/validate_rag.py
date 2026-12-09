"""
Validation script for "Ask your catalogue" (RAG). Fully offline: embeddings
and the LLM are replaced by small deterministic fakes.

Run from the backend directory:
    python tests/validate_rag.py
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.rag.agent import AnswerDraft, ExtractiveAnswerer, ask, build_prompt  # noqa: E402
from app.rag.documents import parse_range, product_to_doc, to_base  # noqa: E402
from app.rag.filters import doc_matches, parse_filters, parse_ranking, strip_filters  # noqa: E402
from app.rag.retrieval import (  # noqa: E402
    BM25Index,
    HybridSearcher,
    reciprocal_rank_fusion,
    tokenize,
)


def _product(name: str, part: str, brand: str, attrs: list[tuple[str, str, str]], weight=None):
    return {
        "identity": {"product_name": name, "manufacturer_part_number": part, "brand_name": brand},
        "attributes": [
            {"label": label, "value": value, "uom": uom, "normalized_value": f"{value} {uom}"}
            for label, value, uom in attrs
        ],
        "physical_specifications": {"weight": weight[0], "weight_uom": weight[1]} if weight else {},
        "quality": {"validation_status": "VALID"},
    }


CATALOGUE = {
    "p1": _product("Centrifugal pump cast iron", "AFT-CP-150", "Acme", [("Power", "1.5", "hp"), ("Voltage", "120", "V")], (38, "lb")),
    "p2": _product("Submersible sump pump", "BRP-SUB-050", "BlueRidge", [("Voltage", "115", "V")], (21, "lb")),
    "p3": _product("Transfer pump self-priming", "HX-PMP-220", "Torrent", [("Voltage", "220", "V")], (31, "kg")),
    "p4": _product("Ball valve stainless steel", "KV-BV-200", "Kestrel", [("Pressure", "1000", "psi")], (4.8, "lb")),
    "p5": _product("Immersion heater", "HX-HTR-2K", "Hearthline", [("Power", "2", "kW"), ("Voltage", "208-240", "V")], (3.2, "kg")),
}
DOCS = [product_to_doc(i, p) for i, p in CATALOGUE.items()]


class KeywordVectorEmbedder:
    """Fake embedder: 'heat' and 'heater' share a dimension, so meaning-level
    matches that BM25 misses can be tested without any API."""

    model = "fake"
    dimensions = 4
    GROUPS = (("pump", "sump", "water"), ("valve",), ("heat", "heater", "warm"), ("motor",))

    def _vector(self, text: str) -> list[float]:
        lower = text.lower()
        return [float(sum(lower.count(w) for w in group)) + 0.01 for group in self.GROUPS]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class ScriptedAnswerer:
    """Returns pre-written drafts in order and records what it was asked."""

    name = "scripted"

    def __init__(self, drafts: list[AnswerDraft]) -> None:
        self.drafts = drafts
        self.calls: list[str | None] = []

    def generate(self, question, hits, filters, feedback=None, ranking=None) -> AnswerDraft:  # type: ignore[no-untyped-def]
        self.calls.append(feedback)
        return self.drafts[min(len(self.calls), len(self.drafts)) - 1]


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


def test_documents_and_units() -> None:
    check(parse_range("208-240") == (208.0, 240.0), "range parse")
    check(parse_range("1-1/2") == (1.0, 1.5) or parse_range("1-1/2") == (1.5, 1.5), "fraction parse")
    check(to_base(38, "lb") == ("weight", 38 * 0.453592), "lb -> kg")
    check(round(to_base(212, "°F")[1], 6) == 100.0, "°F -> °C")  # type: ignore[index]
    p1 = DOCS[0]
    check("Part number: AFT-CP-150" in p1.text, "part number in text")
    check("Power: 1.5 hp" in p1.text and "hp hp" not in p1.text, "unit shown once")
    check(abs(p1.measures["weight"][0][0] - 17.236) < 0.01, "38 lb stored as kg")
    check(abs(p1.measures["power"][0][0] - 1.1186) < 0.001, "1.5 hp stored as kW")
    check(DOCS[4].measures["voltage"] == [(208.0, 240.0)], "voltage range kept")
    # Found by RAG eval run 1 (q14): the model compared 19 lb with 11.5 kg wrongly
    check("Weight: 38 lb (≈ 17.2 kg)" in p1.text, f"base-unit note shown: {p1.text}")
    check("Weight: 3.2 kg" in DOCS[4].text and "(≈ 3.2" not in DOCS[4].text, "no note for base unit")
    print("PASS documents and unit conversion")


def test_filter_parsing() -> None:
    cases = {
        "Which pumps weigh under 30 kg?": ("weight", "lt", 30.0),
        "motors rated above 1 kW": ("power", "gt", 1.0),
        "pumps that need 115 V or less": ("voltage", "le", 115.0),
        "at least 500 psi": ("pressure", "ge", 500.0),
        "a 5 HP air compressor": ("power", "eq", round(5 * 0.7457, 6)),
        "above 100 °C": ("temperature", "gt", 100.0),
    }
    for question, expected in cases.items():
        filters = parse_filters(question)
        check(len(filters) == 1, f"one filter in {question!r}: {filters}")
        got = (filters[0].dimension, filters[0].op, filters[0].value)
        check(got == expected, f"{question!r}: {got} != {expected}")
    check(parse_filters("1/2 inch PVC elbow, part PT100") == [], "lengths and codes are not filters")
    check(parse_filters("Show me Kestrel valves") == [], "no numbers, no filter")
    stripped = strip_filters("Which pumps weigh under 30 kg?", parse_filters("Which pumps weigh under 30 kg?"))
    check(stripped == "Which pumps weigh ?", f"strip: {stripped!r}")
    print("PASS numeric filter parsing")


def test_filter_matching() -> None:
    under_30 = parse_filters("under 30 kg")
    matched = {d.doc_id for d in DOCS if doc_matches(d, under_30)}
    # 38 lb = 17.2 kg passes; 31 kg fails; every doc here has a weight
    check(matched == {"p1", "p2", "p4", "p5"}, f"under 30 kg: {matched}")
    volts_230 = parse_filters("runs on 230 V")
    check({d.doc_id for d in DOCS if doc_matches(d, volts_230)} == {"p5"}, "230 V inside 208-240 range")
    no_weight = product_to_doc("x", _product("Gate valve", "KV-GV", "Kestrel", []))
    check(not doc_matches(no_weight, under_30), "unknown weight never passes a weight filter")
    print("PASS filter matching (unknown values excluded)")


def test_bm25_and_fusion() -> None:
    check(tokenize("Which pumps? KV-BV-200") == ["pump", "kv-bv-200", "kv", "bv", "200"], "tokenizer")
    index = BM25Index([d.text for d in DOCS])
    scores = index.scores("KV-BV-200")
    check(max(range(len(scores)), key=scores.__getitem__) == 3, "exact part number ranks first")
    fused = reciprocal_rank_fusion([[0, 1, 2], [2, 0]])
    check(max(fused, key=fused.__getitem__) == 0, "doc ranked high in both lists wins")
    check(abs(fused[1] - 1 / 62) < 1e-12, "RRF uses k=60")
    print("PASS BM25 and reciprocal rank fusion")


def test_hybrid_search() -> None:
    embedder = KeywordVectorEmbedder()
    searcher = HybridSearcher(DOCS, embedder, embedder.embed_documents([d.text for d in DOCS]))
    keyword, _ = searcher.search("something to warm a tank", mode="keyword")
    semantic, used = searcher.search("something to warm a tank", mode="semantic")
    check(not any(h.doc.doc_id == "p5" for h in keyword), "BM25 misses 'warm' -> heater")
    check(used == "semantic" and semantic[0].doc.doc_id == "p5", "embeddings find the heater")
    hybrid, _ = searcher.search("pump", k=5, filters=parse_filters("under 30 kg"))
    ids = [h.doc.doc_id for h in hybrid]
    check("p3" not in ids and {"p1", "p2"} <= set(ids), f"filters apply before ranking: {ids}")
    plain = HybridSearcher(DOCS)
    _, fallback = plain.search("pump", mode="hybrid")
    check(fallback == "keyword", "no embeddings -> keyword search, reported")
    print("PASS hybrid search, filters and keyword fallback")


def test_graph_grounding_guard() -> None:
    searcher = HybridSearcher(DOCS)
    # 1) model cites one retrieved id and one invented id -> invented id removed
    answerer = ScriptedAnswerer([AnswerDraft(answer="AFT-CP-150", cited_ids=["p1", "p999"], found=True)])
    result = ask("centrifugal pump", searcher, answerer)
    check([c["id"] for c in result.citations] == ["p1"], "only retrieved ids survive")
    check(result.removed_citations == ["p999"] and result.grounded, "invented id reported")
    # 2) model claims an answer with no valid citation -> one retry with feedback
    answerer = ScriptedAnswerer(
        [
            AnswerDraft(answer="Yes, we have it", cited_ids=[], found=True),
            AnswerDraft(answer="Sump pump BRP-SUB-050", cited_ids=["p2"], found=True),
        ]
    )
    result = ask("sump pump", searcher, answerer)
    check(result.attempts == 2 and answerer.calls[1] is not None, "retried with feedback")
    check(result.grounded and [c["id"] for c in result.citations] == ["p2"], "retry grounded")
    # 3) still ungrounded after the retry -> stop and flag it
    answerer = ScriptedAnswerer([AnswerDraft(answer="Trust me", cited_ids=[], found=True)])
    result = ask("pump", searcher, answerer)
    check(result.attempts == 2 and not result.grounded, "ungrounded answer flagged, max 2 calls")
    # 4) nothing passes the filters -> answered without calling the LLM
    answerer = ScriptedAnswerer([AnswerDraft(answer="should not be called", found=True)])
    result = ask("Which pumps are rated above 500 V?", searcher, answerer)
    check(answerer.calls == [] and not result.found, "no LLM call when nothing matches")
    check("above 500 v" in result.answer.lower(), "no-match message names the constraint")
    print("PASS LangGraph workflow: citation guard, retry, no-match route")


def test_superlative_ranking() -> None:
    lightest = parse_ranking("What is the lightest pump?")
    check(lightest is not None and (lightest.dimension, lightest.order) == ("weight", "asc"), "lightest")
    pressure = parse_ranking("Which valve has the highest pressure rating?")
    check(pressure is not None and (pressure.dimension, pressure.order) == ("pressure", "desc"), "highest pressure")
    check(parse_ranking("Which pumps weigh under 30 kg?") is None, "a filter is not a ranking")
    searcher = HybridSearcher(DOCS)
    hits, _ = searcher.search("pump", rank_by=lightest)
    weights = [h.doc.measures["weight"][0][0] for h in hits]
    check(weights == sorted(weights), f"sorted lightest first: {weights}")
    check(hits[0].doc.doc_id == "p2", "21 lb pump (9.5 kg) beats 38 lb and 31 kg")
    # The model names the WRONG pump in its text but classifies p1, p2, p3 as pumps:
    # code must pick the lightest of the classified ones (p2), whatever the text says.
    answerer = ScriptedAnswerer(
        [AnswerDraft(answer="The heaviest-looking 38 lb one", cited_ids=["p1", "p3", "p2"], found=True)]
    )
    result = ask("What is the lightest pump?", searcher, answerer)
    check(result.ranking is not None and "weight" in result.ranking, "ranking reported")
    check([c["id"] for c in result.citations] == ["p2"], f"code picks p2: {result.citations}")
    check("BRP-SUB-050" in result.answer and "9.53 kg" in result.answer, f"answer by code: {result.answer}")
    prompt = build_prompt("What is the lightest pump?", hits, [], ranking=lightest)
    check("Do NOT compare numbers" in prompt and "EVERY" in prompt, "prompt asks only to classify")
    print("PASS superlatives sorted by code")


def test_prompt_and_fallback() -> None:
    searcher = HybridSearcher(DOCS)
    hits, _ = searcher.search("pump", filters=parse_filters("under 30 kg"))
    prompt = build_prompt("Which pumps weigh under 30 kg?", hits, parse_filters("under 30 kg"))
    check("[p1]" in prompt and "already checked by code" in prompt, "prompt lists ids and filters")
    check("Never invent prices" in prompt, "prompt forbids invented facts")
    result = ask("sump pump", searcher, ExtractiveAnswerer())
    check(result.found and result.citations and result.answered_by.startswith("extractive"), "no-LLM fallback")
    print("PASS prompt contents and no-LLM fallback")


def main() -> None:
    test_documents_and_units()
    test_filter_parsing()
    test_filter_matching()
    test_bm25_and_fusion()
    test_hybrid_search()
    test_graph_grounding_guard()
    test_superlative_ranking()
    test_prompt_and_fallback()
    print("All RAG checks passed.")


if __name__ == "__main__":
    main()
