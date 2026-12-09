"""
The agent loop as a LangGraph StateGraph (the "ReAct" pattern).

    START -> model --(tool calls)--> tools -> model -> ...
               |--(final_answer)--> finish -> END
               |--(plain text, no tool call)--> nudge once, then finish
               `--(step budget used up)--> finish

The model chooses tools via Gemini function calling. The finish node is the
grounding guard: product ids in the final answer must have been returned by
a tool during this run; any other id is removed and reported.
"""

from __future__ import annotations

import logging
import operator
import time
from dataclasses import dataclass, field
from typing import Annotated, Any, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import traceable

from app.agent.tools import TOOL_SCHEMAS, CatalogueTools, ids_in
from app.core.config import settings

logger = logging.getLogger("nexora.agent")

MAX_STEPS = 8  # model calls per question; bounds cost and stops loops

SYSTEM_PROMPT = """You are NEXORA's catalogue assistant. Answer questions about the supplier
product catalogue by calling tools. Rules:
- Get every fact from a tool result. Never invent products, ids, prices, stock or specs.
- Counting, grouping and comparing numbers are done by tools (count_products, list_products,
  compare_products); do not count or compare numbers in your head.
- Product ids look like the ids in tool results; use them exactly.
- When you have the answer, call final_answer once. List in product_ids every product the
  answer is about. If the question asks "how many", put the number in count.
- If the catalogue data cannot answer the question (for example prices or stock levels,
  which it does not contain), call final_answer with found=false and say what is missing."""


@dataclass
class ModelTurn:
    """One model response: tool calls and/or text, plus the SDK object to send back."""

    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    text: str | None = None
    raw: Any = None  # provider-specific content (keeps Gemini thought signatures intact)


class AgentModel(Protocol):
    name: str

    def respond(self, messages: list[dict[str, Any]]) -> ModelTurn: ...


class GeminiAgentModel:
    """Gemini function calling over the configured model chain."""

    def __init__(self) -> None:
        self.name = settings.gemini_model

    def _contents(self, messages: list[dict[str, Any]], types: Any) -> list[Any]:
        contents: list[Any] = []
        for message in messages:
            if message["role"] == "user":
                contents.append(types.Content(role="user", parts=[types.Part.from_text(text=message["text"])]))
            elif message["role"] == "model":
                if message.get("raw") is not None:
                    contents.append(message["raw"])  # exact model content incl. signatures
                else:
                    parts = [types.Part.from_function_call(name=n, args=a) for n, a in message["calls"]]
                    if message.get("text"):
                        parts.insert(0, types.Part.from_text(text=message["text"]))
                    contents.append(types.Content(role="model", parts=parts))
            else:  # tool results
                contents.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(name=r["name"], response={"result": r["result"]})
                            for r in message["results"]
                        ],
                    )
                )
        return contents

    @traceable(run_type="llm", name="gemini_agent_step")
    def respond(self, messages: list[dict[str, Any]]) -> ModelTurn:
        from app.services.gemini import ExtractionError, _load_genai_types, get_gemini_client

        client, types = get_gemini_client(), _load_genai_types()
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.0,
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=s["name"], description=s["description"], parameters_json_schema=s["parameters"]
                        )
                        for s in TOOL_SCHEMAS
                    ]
                )
            ],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        last_error: Exception | None = None
        for model in settings.gemini_model_chain:
            for attempt in range(2):
                try:
                    response = client.models.generate_content(
                        model=model, contents=self._contents(messages, types), config=config
                    )
                    self.name = model
                    content = response.candidates[0].content if response.candidates else None
                    calls = [(c.name, dict(c.args or {})) for c in (response.function_calls or [])]
                    text = None
                    if content and content.parts:
                        text = "".join(p.text for p in content.parts if getattr(p, "text", None)) or None
                    return ModelTurn(calls=calls, text=text, raw=content)
                except Exception as exc:  # noqa: BLE001 — retry, then next model
                    last_error = exc
                    logger.info("Agent step with %s failed (attempt %d): %s", model, attempt + 1, exc)
                    if attempt == 0:
                        time.sleep(2.0)
        raise ExtractionError(f"Gemini could not run the agent: {last_error}", status_code=503) from last_error


class AgentState(TypedDict, total=False):
    question: str
    messages: Annotated[list[dict[str, Any]], operator.add]
    steps: int
    nudged: bool
    seen_ids: set[str]
    final: dict[str, Any] | None
    tool_calls: Annotated[list[dict[str, Any]], operator.add]


def build_agent_graph(tools: CatalogueTools, model: AgentModel) -> Any:
    """Compile the loop for one catalogue snapshot and one model."""

    def call_model(state: AgentState) -> AgentState:
        turn = model.respond(state["messages"])
        message = {"role": "model", "calls": turn.calls, "text": turn.text, "raw": turn.raw}
        final = next((args for name, args in turn.calls if name == "final_answer"), None)
        return {"messages": [message], "steps": state.get("steps", 0) + 1, "final": final}

    def run_tools(state: AgentState) -> AgentState:
        last = state["messages"][-1]
        results, log = [], []
        seen = set(state.get("seen_ids", set()))
        for name, args in last["calls"]:
            if name == "final_answer":
                continue
            result = tools.call(name, args)
            seen |= ids_in(result)
            results.append({"name": name, "result": result})
            log.append({"tool": name, "args": args, "ids_returned": sorted(ids_in(result))})
        return {"messages": [{"role": "tool", "results": results}], "seen_ids": seen, "tool_calls": log}

    def nudge(state: AgentState) -> AgentState:
        return {
            "nudged": True,
            "messages": [{"role": "user", "text": "Call final_answer now with your answer."}],
        }

    def route(state: AgentState) -> str:
        if state.get("final") is not None or state.get("steps", 0) >= MAX_STEPS:
            return END
        last = state["messages"][-1]
        if any(name != "final_answer" for name, _ in last["calls"]):
            return "tools"
        return END if state.get("nudged") else "nudge"

    graph = StateGraph(AgentState)
    graph.add_node("model", call_model)
    graph.add_node("tools", run_tools)
    graph.add_node("nudge", nudge)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route, ["tools", "nudge", END])
    graph.add_edge("tools", "model")
    graph.add_edge("nudge", "model")
    return graph.compile()


@dataclass
class AgentResult:
    question: str
    answer: str
    found: bool
    count: int | None
    product_ids: list[str]
    removed_ids: list[str]
    tool_calls: list[dict[str, Any]]
    steps: int
    finished: bool  # False when the step budget ran out before final_answer
    model: str
    latency_ms: int

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def run_agent(question: str, tools: CatalogueTools, model: AgentModel) -> AgentResult:
    """Answer one question (synchronous: call via asyncio.to_thread from routes)."""
    started = time.perf_counter()
    graph = build_agent_graph(tools, model)
    state: AgentState = graph.invoke(
        {"question": question, "messages": [{"role": "user", "text": question}], "seen_ids": set(), "tool_calls": []},
        config={"run_name": "catalogue_agent", "tags": ["nexora", "agent"], "recursion_limit": 4 * MAX_STEPS},
    )
    final = state.get("final")
    seen = state.get("seen_ids", set())
    if final is None:
        last_text = next((m.get("text") for m in reversed(state["messages"]) if m["role"] == "model" and m.get("text")), None)
        final = {"answer": last_text or "The agent stopped before reaching an answer.", "found": False}
        finished = False
    else:
        finished = True
    claimed = [str(i) for i in final.get("product_ids") or []]
    kept = [i for i in dict.fromkeys(claimed) if i in seen]
    count = final.get("count")
    return AgentResult(
        question=question,
        answer=str(final.get("answer", "")),
        found=bool(final.get("found", True)),
        count=int(count) if isinstance(count, (int, float)) else None,
        product_ids=kept,
        removed_ids=[i for i in claimed if i not in seen],
        tool_calls=state.get("tool_calls", []),
        steps=state.get("steps", 0),
        finished=finished,
        model=model.name,
        latency_ms=round((time.perf_counter() - started) * 1000),
    )
