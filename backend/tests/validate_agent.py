"""
Validation script for the catalogue agent (tools + LangGraph loop).
Fully offline: the model is a scripted fake that returns fixed tool calls.

Run from the backend directory:
    python tests/validate_agent.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.agent.graph import MAX_STEPS, ModelTurn, run_agent  # noqa: E402
from app.agent.tools import TOOL_SCHEMAS, CatalogueTools, ids_in  # noqa: E402


def _product(name, part, brand, maker, status, weight=None, missing=()):  # type: ignore[no-untyped-def]
    return {
        "identity": {"product_name": name, "manufacturer_part_number": part, "brand_name": brand, "manufacturer_name": maker},
        "attributes": [],
        "physical_specifications": {"weight": weight[0], "weight_uom": weight[1]} if weight else {},
        "quality": {"validation_status": status, "missing_fields": list(missing), "warnings": []},
    }


PRODUCTS = [
    ("p1", _product("Centrifugal pump", "P-1", "Acme", "Acme Inc", "VALID", (38, "lb"))),
    ("p2", _product("Sump pump", "P-2", "Acme", "Acme Inc", "NEEDS_REVIEW", (21, "lb"))),
    ("p3", _product("Transfer pump", "P-3", "Torrent", None, "NEEDS_REVIEW", (31, "kg"), ["manufacturer_name"])),
    ("v1", _product("Ball valve", "V-1", "Kestrel", "Kestrel Valves", "VALID", (1.2, "lb"))),
    ("v2", _product("Gate valve", None, "Kestrel", "Kestrel Valves", "WARNING", None, ["manufacturer_part_number"])),
]


class ScriptedModel:
    """Returns pre-written turns; records the messages it saw."""

    name = "scripted"

    def __init__(self, turns: list[ModelTurn]) -> None:
        self.turns, self.seen = turns, []

    def respond(self, messages: list[dict[str, Any]]) -> ModelTurn:
        self.seen.append(list(messages))
        return self.turns[min(len(self.seen), len(self.turns)) - 1]


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


def test_tools() -> None:
    tools = CatalogueTools(PRODUCTS)
    counts = tools.count_products(group_by="status")
    check(counts["total"] == 5 and counts["groups"] == {"VALID": 2, "NEEDS_REVIEW": 2, "WARNING": 1}, f"count by status {counts}")
    by_brand = tools.count_products(group_by="brand", status="NEEDS_REVIEW")
    check(by_brand["groups"] == {"Acme": 1, "Torrent": 1}, f"filtered grouping {by_brand}")
    missing = tools.list_products(missing_field="manufacturer_name")
    check([r["id"] for r in missing["results"]] == ["p3"], "missing manufacturer")
    kestrel = tools.list_products(brand="kestrel")
    check(kestrel["total"] == 2, "brand filter is case-insensitive")
    compared = tools.compare_products(["p1", "p2", "p3", "v2", "zzz"], "weight")
    order = [v["id"] for v in compared["lowest_to_highest"]]
    check(order == ["p2", "p1", "p3"], f"weights compared after unit conversion: {order}")
    check(compared["no_value"] == ["v2"] and compared["unknown_ids"] == ["zzz"], "missing and unknown reported")
    search = tools.search_catalogue("pumps under 15 kg")
    check({r["id"] for r in search["results"]} == {"p2"}, f"search applies numeric filters: {search}")
    check("error" in tools.get_product("nope"), "unknown id is an error result")
    check("error" in tools.call("drop_database", {}), "unknown tool is an error result")
    check("error" in tools.call("count_products", {"bogus": 1}), "bad arguments are an error result")
    check(ids_in({"a": [{"id": "x"}, {"b": {"id": "y"}}], "no_value": ["z"]}) == {"x", "y", "z"}, "ids_in walks results")
    check({s["name"] for s in TOOL_SCHEMAS} >= set(tools.registry()) | {"final_answer"}, "every tool has a schema")
    print("PASS tools: counts, grouping, filters, unit-aware comparison, safe errors")


def test_loop_and_grounding() -> None:
    tools = CatalogueTools(PRODUCTS)
    model = ScriptedModel(
        [
            ModelTurn(calls=[("list_products", {"status": "NEEDS_REVIEW"})]),
            ModelTurn(
                calls=[("final_answer", {"answer": "2 need review", "product_ids": ["p2", "p3", "p999"], "count": 2, "found": True})]
            ),
        ]
    )
    result = run_agent("How many need review?", tools, model)
    check(result.finished and result.steps == 2, "two model steps")
    check(result.product_ids == ["p2", "p3"] and result.removed_ids == ["p999"], "invented id removed")
    check(result.count == 2 and result.tool_calls[0]["tool"] == "list_products", "count and tool log kept")
    tool_message = model.seen[1][-1]
    check(tool_message["role"] == "tool" and tool_message["results"][0]["result"]["total"] == 2, "tool result fed back")
    print("PASS agent loop: tool result fed back, grounding guard removes invented ids")


def test_nudge_and_step_limit() -> None:
    tools = CatalogueTools(PRODUCTS)
    chatty = ScriptedModel([ModelTurn(text="I think it is p1."), ModelTurn(text="Still talking.")])
    result = run_agent("Which pump?", tools, chatty)
    check(result.steps == 2 and not result.finished, "plain text -> one nudge, then stop")
    check(any(m.get("text", "").startswith("Call final_answer") for m in chatty.seen[1]), "nudge message sent")
    check(not result.found and result.product_ids == [], "unfinished run answers nothing as fact")
    looping = ScriptedModel([ModelTurn(calls=[("count_products", {})])])
    result = run_agent("Loop forever", tools, looping)
    check(result.steps == MAX_STEPS and not result.finished, f"step budget enforced ({result.steps})")
    print(f"PASS nudge once, stop after {MAX_STEPS} model steps")


def test_refusal() -> None:
    tools = CatalogueTools(PRODUCTS)
    model = ScriptedModel([ModelTurn(calls=[("final_answer", {"answer": "No prices in the data.", "found": False})])])
    result = run_agent("What does p1 cost?", tools, model)
    check(result.finished and not result.found and result.steps == 1, "refusal without tools")
    print("PASS refusal path")


def main() -> None:
    test_tools()
    test_loop_and_grounding()
    test_nudge_and_step_limit()
    test_refusal()
    print("All agent validation checks passed.")


if __name__ == "__main__":
    main()
