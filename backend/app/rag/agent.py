"""
"Ask your catalogue" as a LangGraph workflow.

    START -> plan -> retrieve --(no match)--> no_match -> END
                        |
                        v
                     answer -> check --(ungrounded, retry left)--> answer
                                  |
                                  v
                                 END

plan      read numeric filters from the question (deterministic, app/rag/filters.py)
retrieve  hybrid search through a LangChain BaseRetriever (so LangSmith records it)
no_match  nothing passes the filters: say so without calling the LLM
answer    Gemini writes a short answer and lists the product ids it used
check     drop cited ids that were not retrieved; if the model claims an answer
          but cites nothing valid, retry once with that feedback

Calling the LLM is the only step that can invent things, so the graph checks
its citations against what retrieval actually returned (grounding guard).
LangSmith tracing is on only when LANGSMITH_TRACING and LANGSMITH_API_KEY are set.
"""

from __future__ import annotations

import logging
import operator
import time
from collections.abc import Sequence
from typing import Annotated, Any, Protocol, TypedDict

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langgraph.graph import END, START, StateGraph
from langsmith import traceable
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from app.core.config import settings
from app.rag.documents import BASE_UNITS
from app.rag.filters import (
    NumericFilter,
    Ranking,
    parse_filters,
    parse_ranking,
    ranking_value,
    strip_filters,
)
from app.rag.retrieval import Hit, HybridSearcher, SearchMode

logger = logging.getLogger("nexora.rag")

MAX_ANSWER_ATTEMPTS = 2


# ----------------------------------------------------------------- LangChain retriever


class CatalogueRetriever(BaseRetriever):
    """
    LangChain retriever over a HybridSearcher. Usable in any LangChain chain;
    here the graph's retrieve node calls it so the step shows up in traces.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    searcher: Any
    k: int = 6
    mode: SearchMode = "hybrid"
    filters: list[NumericFilter] = Field(default_factory=list)
    rank_by: Ranking | None = None
    _hits: list[Hit] = PrivateAttr(default_factory=list)
    _used_mode: SearchMode = PrivateAttr(default="hybrid")

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        hits, used = self.searcher.search(
            query, k=self.k, filters=self.filters, mode=self.mode, rank_by=self.rank_by
        )
        self._hits, self._used_mode = hits, used
        return [
            Document(
                page_content=hit.doc.text,
                metadata={
                    "id": hit.doc.doc_id,
                    "title": hit.doc.title,
                    "score": hit.score,
                    "keyword_rank": hit.keyword_rank,
                    "semantic_rank": hit.semantic_rank,
                    **hit.doc.metadata,
                },
            )
            for hit in hits
        ]


# ----------------------------------------------------------------- answer generation


class AnswerDraft(BaseModel):
    """What the LLM must return (enforced with structured output)."""

    answer: str = Field(description="Short answer for the user, using only the entries.")
    cited_ids: list[str] = Field(
        default_factory=list, description="Exact ids of the entries the answer relies on."
    )
    found: bool = Field(description="False when the entries do not answer the question.")


class Answerer(Protocol):
    """Writes an answer from retrieved hits (Gemini in production, fakes in tests)."""

    name: str

    def generate(
        self,
        question: str,
        hits: Sequence[Hit],
        filters: Sequence[NumericFilter],
        feedback: str | None = None,
        ranking: Ranking | None = None,
    ) -> AnswerDraft: ...


ANSWER_INSTRUCTIONS = """You answer questions about a supplier product catalogue using ONLY the
catalogue entries given below.

Rules:
- Use only facts written in the entries. Never invent prices, stock levels, specifications
  or products. If something is not in the entries, say it is not in the catalogue data.
- Put the exact id (the text in square brackets) of every product you mention in cited_ids.
- The entries can include products that do not fit the question: leave those out. Only
  include products of the kind the question asks for (a pump is not a motor, a fan is not
  a pump), judged from the product name and description.
- If no entry answers the question, set found to false, say briefly what is missing and
  leave cited_ids empty (or cite only the closest entry while saying it does not match).
- Keep it short: one or two sentences, or a short list naming product and part number."""


def build_prompt(
    question: str,
    hits: Sequence[Hit],
    filters: Sequence[NumericFilter],
    feedback: str | None = None,
    ranking: Ranking | None = None,
) -> str:
    """The full prompt sent to the model (kept separate so it can be tested and logged)."""
    parts = [ANSWER_INSTRUCTIONS]
    if ranking:
        parts.append(
            f"This question asks for an extreme value ({ranking.text}). Do NOT compare numbers: "
            "code will do that after unit conversion. Your only job: put in cited_ids EVERY "
            "entry that is the kind of product the question asks about (e.g. every motor), "
            "and set found to true if there is at least one."
        )
    if filters:
        checks = "; ".join(f.describe() for f in filters)
        parts.append(
            "These numeric constraints were already checked by code, and every entry "
            f"below satisfies them: {checks}."
        )
    if feedback:
        parts.append(f"Your previous answer was rejected: {feedback}")
    entries = "\n\n".join(f"[{hit.doc.doc_id}]\n{hit.doc.text}" for hit in hits)
    parts.append(f"CATALOGUE ENTRIES:\n{entries}")
    parts.append(f"QUESTION: {question}")
    return "\n\n".join(parts)


class GeminiAnswerer:
    """Gemini with structured output; tries the configured model chain in order."""

    def __init__(self) -> None:
        self.name = settings.gemini_model

    @traceable(run_type="llm", name="gemini_answer")
    def generate(
        self,
        question: str,
        hits: Sequence[Hit],
        filters: Sequence[NumericFilter],
        feedback: str | None = None,
        ranking: Ranking | None = None,
    ) -> AnswerDraft:
        from app.services.gemini import ExtractionError, _load_genai_types, get_gemini_client

        client = get_gemini_client()
        types = _load_genai_types()
        prompt = build_prompt(question, hits, filters, feedback, ranking)
        last_error: Exception | None = None
        tries = 1 if settings.groq_api_key else 2  # with a backup provider, fail over fast
        for model in settings.gemini_model_chain:
            for attempt in range(tries):
                try:
                    response = client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_schema=AnswerDraft,
                            temperature=0.0,
                        ),
                    )
                    self.name = model
                    parsed = getattr(response, "parsed", None)
                    if isinstance(parsed, AnswerDraft):
                        return parsed
                    return AnswerDraft.model_validate_json(response.text or "")
                except Exception as exc:  # noqa: BLE001 — try again, then next model
                    last_error = exc
                    logger.info("RAG answer with %s failed (attempt %d): %s", model, attempt + 1, exc)
                    if attempt < tries - 1:
                        time.sleep(2.0)
        raise ExtractionError(
            f"Gemini could not answer: {last_error}", status_code=503
        ) from last_error


class ExtractiveAnswerer:
    """No-LLM fallback (Gemini not configured): list the best matches honestly."""

    name = "extractive (no LLM)"

    def generate(
        self,
        question: str,
        hits: Sequence[Hit],
        filters: Sequence[NumericFilter],
        feedback: str | None = None,
        ranking: Ranking | None = None,
    ) -> AnswerDraft:
        top = list(hits[:3])
        if not top:
            return AnswerDraft(answer="No matching products found.", found=False)
        names = "; ".join(
            f"{h.doc.title}" + (f" ({h.doc.metadata['part_number']})" if h.doc.metadata.get("part_number") else "")
            for h in top
        )
        return AnswerDraft(
            answer=f"Closest matching products: {names}.",
            cited_ids=[h.doc.doc_id for h in top],
            found=True,
        )


class GroqAnswerer:
    """Backup LLM (Groq, JSON mode validated by the same AnswerDraft model)."""

    name = "groq"

    def generate(
        self,
        question: str,
        hits: Sequence[Hit],
        filters: Sequence[NumericFilter],
        feedback: str | None = None,
        ranking: Ranking | None = None,
    ) -> AnswerDraft:
        from app.services.groq import groq_json

        draft, model = groq_json(
            "You answer questions about a product catalogue using only the products given.",
            build_prompt(question, hits, filters, feedback, ranking),
            AnswerDraft,
            temperature=0.0,
        )
        self.name = f"groq:{model}"
        return draft


class ChainAnswerer:
    """
    Try answerers in order until one succeeds: Gemini -> Groq -> extractive.
    The last one never calls an LLM, so a question always gets an answer.
    """

    def __init__(self, answerers: Sequence[Any]) -> None:
        self.answerers = list(answerers)
        self.name = self.answerers[0].name

    def generate(
        self,
        question: str,
        hits: Sequence[Hit],
        filters: Sequence[NumericFilter],
        feedback: str | None = None,
        ranking: Ranking | None = None,
    ) -> AnswerDraft:
        last_error: Exception | None = None
        for answerer in self.answerers:
            try:
                draft = answerer.generate(question, hits, filters, feedback, ranking)
                self.name = answerer.name
                return draft
            except Exception as exc:  # noqa: BLE001 — fall through to the next provider
                last_error = exc
                logger.warning("Answerer %s failed, trying the next one: %s", answerer.name, str(exc)[:160])
        raise RuntimeError(f"Every answerer failed: {last_error}") from last_error


def default_answerer() -> ChainAnswerer:
    """Gemini (if configured) -> Groq (if configured) -> extractive (always)."""
    from app.services.groq import groq_available

    chain: list[Any] = []
    if settings.gemini_api_key:
        chain.append(GeminiAnswerer())
    if groq_available():
        chain.append(GroqAnswerer())
    chain.append(ExtractiveAnswerer())
    return ChainAnswerer(chain)


# ----------------------------------------------------------------- the graph


class AskState(TypedDict, total=False):
    question: str
    top_k: int
    mode: SearchMode
    filters: list[NumericFilter]
    ranking: Ranking | None
    search_query: str
    hits: list[Hit]
    search_mode: SearchMode
    draft: AnswerDraft | None
    attempts: int
    feedback: str | None
    answer: str
    citations: list[str]
    found: bool
    grounded: bool
    removed_citations: list[str]
    trace: Annotated[list[str], operator.add]


def build_graph(searcher: HybridSearcher, answerer: Answerer) -> Any:
    """Compile the workflow for one corpus and one answerer."""

    def plan(state: AskState) -> AskState:
        filters = parse_filters(state["question"])
        ranking = parse_ranking(state["question"])
        note = ", ".join(f.describe() for f in filters) or "none"
        query = strip_filters(state["question"], filters) or state["question"]
        steps = [f"plan: numeric filters {note}; search text '{query}'"]
        if ranking:
            steps.append(f"plan: {ranking.describe()}")
        return {
            "filters": filters,
            "ranking": ranking,
            "search_query": query,
            "attempts": 0,
            "trace": steps,
        }

    def retrieve(state: AskState) -> AskState:
        retriever = CatalogueRetriever(
            searcher=searcher,
            k=state.get("top_k", settings.rag_top_k),
            mode=state.get("mode", "hybrid"),
            filters=state.get("filters", []),
            rank_by=state.get("ranking"),
        )
        retriever.invoke(state.get("search_query") or state["question"])
        hits = retriever._hits
        return {
            "hits": hits,
            "search_mode": retriever._used_mode,
            "trace": [f"retrieve: {len(hits)} products via {retriever._used_mode} search"],
        }

    def no_match(state: AskState) -> AskState:
        constraint = "; ".join(f.text for f in state.get("filters", []))
        message = (
            f"No product in the catalogue matches {constraint}."
            if constraint
            else "No product in the catalogue matches this question."
        )
        return {
            "answer": message,
            "citations": [],
            "found": False,
            "grounded": True,
            "removed_citations": [],
            "trace": ["no_match: nothing passed retrieval, answered without the LLM"],
        }

    def answer(state: AskState) -> AskState:
        draft = answerer.generate(
            state["question"],
            state["hits"],
            state.get("filters", []),
            state.get("feedback"),
            ranking=state.get("ranking"),
        )
        attempts = state.get("attempts", 0) + 1
        return {"draft": draft, "attempts": attempts, "trace": [f"answer: attempt {attempts}"]}

    def check(state: AskState) -> AskState:
        draft = state["draft"]
        assert draft is not None
        retrieved = {hit.doc.doc_id for hit in state["hits"]}
        valid = list(dict.fromkeys(c for c in draft.cited_ids if c in retrieved))
        removed = [c for c in draft.cited_ids if c not in retrieved]
        grounded = (not draft.found) or bool(valid)
        feedback = None
        if not grounded:
            feedback = (
                "it claims an answer but cites no id from the entries. Cite the exact "
                "bracketed ids you used, or set found to false."
            )
        note = f"check: {len(valid)} valid citations"
        if removed:
            note += f", removed {len(removed)} not retrieved ({', '.join(removed)})"
        answer_text = draft.answer
        ranking = state.get("ranking")
        if ranking is not None and draft.found and valid:
            # The model classified which products are the right kind; code picks
            # the extreme. In RAG eval runs 1-3 the model compared "46 lb" with
            # "31 kg" by the raw number, so it never does the comparison itself.
            matching = [hit for hit in state["hits"] if hit.doc.doc_id in set(valid)]
            best = matching[0]  # hits are already sorted by value in the asked direction
            value = ranking_value(best.doc, ranking)
            part = best.doc.metadata.get("part_number")
            answer_text = (
                f"{best.doc.title}{f' ({part})' if part else ''} is the {ranking.text} match: "
                f"{value:.3g} {BASE_UNITS[ranking.dimension]}, compared by code across "
                f"{len(matching)} matching product{'s' if len(matching) != 1 else ''}."
            )
            valid = [best.doc.doc_id]
            note += f"; code picked {best.doc.doc_id} as {ranking.text} of {len(matching)}"
        return {
            "answer": answer_text,
            "citations": valid,
            "found": draft.found,
            "grounded": grounded,
            "removed_citations": removed,
            "feedback": feedback,
            "trace": [note + ("" if grounded else " -> ungrounded")],
        }

    def after_retrieve(state: AskState) -> str:
        return "answer" if state.get("hits") else "no_match"

    def after_check(state: AskState) -> str:
        if not state.get("grounded") and state.get("attempts", 0) < MAX_ANSWER_ATTEMPTS:
            return "answer"
        return END

    graph = StateGraph(AskState)
    graph.add_node("plan", plan)
    graph.add_node("retrieve", retrieve)
    graph.add_node("no_match", no_match)
    graph.add_node("answer", answer)
    graph.add_node("check", check)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "retrieve")
    graph.add_conditional_edges("retrieve", after_retrieve, ["answer", "no_match"])
    graph.add_edge("no_match", END)
    graph.add_edge("answer", "check")
    graph.add_conditional_edges("check", after_check, ["answer", END])
    return graph.compile()


class AskResult(BaseModel):
    """API response for one question."""

    question: str
    answer: str
    found: bool
    grounded: bool
    citations: list[dict[str, Any]]
    retrieved: list[dict[str, Any]]
    filters: list[str]
    ranking: str | None
    search_mode: str
    answered_by: str
    attempts: int
    removed_citations: list[str]
    trace: list[str]
    latency_ms: int


def _hit_summary(hit: Hit) -> dict[str, Any]:
    return {
        "id": hit.doc.doc_id,
        "title": hit.doc.title,
        "score": hit.score,
        "keyword_rank": hit.keyword_rank,
        "semantic_rank": hit.semantic_rank,
        **hit.doc.metadata,
    }


def ask(
    question: str,
    searcher: HybridSearcher,
    answerer: Answerer,
    top_k: int | None = None,
    mode: SearchMode = "hybrid",
) -> AskResult:
    """Run the graph once (synchronous: call it via asyncio.to_thread from routes)."""
    started = time.perf_counter()
    graph = build_graph(searcher, answerer)
    state: AskState = graph.invoke(
        {"question": question, "top_k": top_k or settings.rag_top_k, "mode": mode, "trace": []},
        config={"run_name": "ask_catalogue", "tags": ["nexora", "rag"]},
    )
    hits: list[Hit] = state.get("hits", [])
    by_id = {hit.doc.doc_id: hit for hit in hits}
    citations = [_hit_summary(by_id[c]) for c in state.get("citations", []) if c in by_id]
    return AskResult(
        question=question,
        answer=state.get("answer", ""),
        found=state.get("found", False),
        grounded=state.get("grounded", True),
        citations=citations,
        retrieved=[_hit_summary(h) for h in hits],
        filters=[f.describe() for f in state.get("filters", [])],
        ranking=state["ranking"].describe() if state.get("ranking") else None,
        search_mode=state.get("search_mode", mode),
        answered_by=answerer.name if state.get("attempts") else "rules (no LLM call)",
        attempts=state.get("attempts", 0),
        removed_citations=state.get("removed_citations", []),
        trace=state.get("trace", []),
        latency_ms=round((time.perf_counter() - started) * 1000),
    )
