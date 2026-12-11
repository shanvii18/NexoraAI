"""
Validation script for provider fallback (Gemini -> Groq -> no-LLM answer).

No network: Gemini and Groq calls are replaced with fakes.
- groq_json validates replies, moves to the next model on bad output, stops on a rejected key;
- product extraction falls back to Groq only when Gemini fails and Groq is configured;
- RAG answers go Gemini -> Groq -> extractive, so a question always gets an answer;
- a failing query embedding degrades search to keyword instead of failing;
- with MongoDB: /api/ask and /api/agent still answer (HTTP 200) with no LLM available.

Run from the backend directory:
    python tests/validate_fallback.py
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import httpx  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.models.product import AttributeStatus, Product, ProductAttribute  # noqa: E402
from app.rag import agent as rag_agent  # noqa: E402
from app.rag.agent import AnswerDraft, ChainAnswerer, ExtractiveAnswerer, GroqAnswerer  # noqa: E402
from app.rag.documents import CatalogueDoc  # noqa: E402
from app.rag.retrieval import HybridSearcher  # noqa: E402
from app.services import gemini, groq  # noqa: E402

SAMPLE_FILE = BACKEND_ROOT.parent / "public" / "samples" / "riverside_supply_catalogue.csv"
TEST_DB = "nexora_fallback_test"


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


class Settings:
    """Temporarily override settings fields."""

    def __init__(self, **values: Any) -> None:
        self.values, self.saved = values, {}

    def __enter__(self) -> None:
        for key, value in self.values.items():
            self.saved[key] = getattr(settings, key)
            setattr(settings, key, value)

    def __exit__(self, *_: Any) -> None:
        for key, value in self.saved.items():
            setattr(settings, key, value)


def http_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return httpx.HTTPStatusError("error", request=request, response=httpx.Response(status, request=request))


def test_groq_json() -> None:
    calls: list[str] = []
    replies = {"model-a": "not json", "model-b": json.dumps({"answer": "ok", "cited_ids": ["x"], "found": True})}

    def fake_chat(model: str, system: str, user: str, temperature: float) -> str:
        calls.append(model)
        check("JSON Schema" in system and "cited_ids" in system, "schema is sent in the prompt")
        return replies[model]

    original = groq._chat
    groq._chat = fake_chat  # type: ignore[assignment]
    try:
        with Settings(groq_api_key="test-key", groq_models="model-a,model-b"):
            draft, model = groq.groq_json("instr", "question", AnswerDraft)
            check(draft.answer == "ok" and model == "model-b" and calls == ["model-a", "model-b"], "invalid reply -> next model")

            def rejected(*_: Any) -> str:
                raise http_error(401)

            groq._chat = rejected  # type: ignore[assignment]
            try:
                groq.groq_json("instr", "q", AnswerDraft)
                check(False, "a rejected key must raise")
            except groq.GroqError as exc:
                check("rejected" in str(exc), "401 stops at once with a clear message")
        with Settings(groq_api_key=None):
            check(not groq.groq_available(), "off without a key")
            try:
                groq.groq_json("instr", "q", AnswerDraft)
                check(False, "must raise without a key")
            except groq.GroqError:
                pass
    finally:
        groq._chat = original  # type: ignore[assignment]
    print("PASS groq_json: schema in prompt, invalid output -> next model, 401 -> stop, off without key")


def test_model_discovery() -> None:
    """Retired model ids (404) -> pick a live model from GET /models."""
    listing = {"data": [
        {"id": "whisper-large-v3", "active": True},
        {"id": "llama-3.1-8b-instant", "active": True},
        {"id": "openai/gpt-oss-120b", "active": True},
        {"id": "meta-llama/llama-guard-4-12b", "active": True},
        {"id": "old-model", "active": False},
    ]}
    request = httpx.Request("GET", "https://api.groq.com/openai/v1/models")
    original_get, original_chat = httpx.get, groq._chat
    groq._discovered = None
    httpx.get = lambda *a, **k: httpx.Response(200, json=listing, request=request)  # type: ignore[assignment]
    calls: list[str] = []

    def chat(model: str, *rest: Any) -> str:
        calls.append(model)
        if model in ("retired-a", "retired-b"):
            raise http_error(404)
        return json.dumps({"answer": "ok", "cited_ids": [], "found": False})

    groq._chat = chat  # type: ignore[assignment]
    try:
        check(groq.discover_models() == ["openai/gpt-oss-120b", "llama-3.1-8b-instant"], f"chat models ranked, speech/guard/inactive dropped: {groq._discovered}")
        with Settings(groq_api_key="k", groq_models="retired-a,retired-b"):
            _, model = groq.groq_json("i", "q", AnswerDraft)
            check(model == "openai/gpt-oss-120b" and calls == ["retired-a", "retired-b", "openai/gpt-oss-120b"], f"falls through to a live model: {calls}")
        calls.clear()

        def busy(model: str, *rest: Any) -> str:
            calls.append(model)
            raise http_error(503)

        groq._chat = busy  # type: ignore[assignment]
        with Settings(groq_api_key="k", groq_models="m1"):
            try:
                groq.groq_json("i", "q", AnswerDraft)
                check(False, "503 must raise")
            except groq.GroqError as exc:
                check(calls == ["m1"] and "tried m1" in str(exc), "an outage (503) does not trigger discovery")
    finally:
        httpx.get, groq._chat = original_get, original_chat  # type: ignore[assignment]
        groq._discovered = None
    print("PASS model discovery: retired ids (404) -> best live chat model; outages do not trigger it")


def test_extraction_fallback() -> None:
    def gemini_down(payload: str) -> Product:
        raise gemini.ExtractionError("quota exhausted", status_code=502)

    product_json = json.dumps({"identity": {"manufacturer_part_number": "BRP-1", "brand_name": "BlueRidge"}})
    original_gemini, original_chat = gemini._call_gemini_for_product, groq._chat
    gemini._call_gemini_for_product = gemini_down  # type: ignore[assignment]
    groq._chat = lambda *a: product_json  # type: ignore[assignment]
    try:
        with Settings(groq_api_key="test-key", groq_models="m"):
            product = gemini.call_gemini_for_product("row")
            check(product.identity.manufacturer_part_number == "BRP-1", "Groq extracts when Gemini fails")
        with Settings(groq_api_key=None):
            try:
                gemini.call_gemini_for_product("row")
                check(False, "without Groq the Gemini error must surface")
            except gemini.ExtractionError as exc:
                check(exc.message == "quota exhausted", "original error kept when there is no backup")
        groq._chat = lambda *a: "{broken"  # type: ignore[assignment]
        with Settings(groq_api_key="test-key", groq_models="m"):
            try:
                gemini.call_gemini_for_product("row")
                check(False, "both down must raise, never fabricate")
            except gemini.ExtractionError as exc:
                check("busy" in exc.message, "both providers down -> friendly retry message")
    finally:
        gemini._call_gemini_for_product, groq._chat = original_gemini, original_chat  # type: ignore[assignment]
    print("PASS extraction: Gemini fails -> Groq; no Groq -> original error; both fail -> error, nothing invented")


def docs() -> list[CatalogueDoc]:
    return [
        CatalogueDoc(doc_id="p1", title="Submersible sump pump", text="Submersible sump pump 115 V", metadata={"part_number": "P-1"}),
        CatalogueDoc(doc_id="p2", title="AC induction motor", text="AC induction motor 230 V 3 hp", metadata={"part_number": "M-1"}),
    ]


class Broken:
    name = "gemini-broken"

    def generate(self, *args: Any, **kwargs: Any) -> AnswerDraft:
        raise RuntimeError("429 RESOURCE_EXHAUSTED")


class BrokenEmbedder:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        raise RuntimeError("embedding quota exhausted")


def test_answer_chain() -> None:
    searcher = HybridSearcher(docs())
    original = groq._chat
    groq._chat = lambda *a: json.dumps({"answer": "The sump pump.", "cited_ids": ["p1"], "found": True})  # type: ignore[assignment]
    try:
        with Settings(groq_api_key="test-key", groq_models="llama-test"):
            chain = ChainAnswerer([Broken(), GroqAnswerer(), ExtractiveAnswerer()])
            result = rag_agent.ask("Which pump is submersible?", searcher, chain)
            check(result.answer == "The sump pump." and result.answered_by == "groq:llama-test", f"Gemini down -> Groq answers: {result.answered_by}")
        groq._chat = lambda *a: (_ for _ in ()).throw(http_error(503))  # type: ignore[assignment]
        with Settings(groq_api_key="test-key", groq_models="llama-test"):
            chain = ChainAnswerer([Broken(), GroqAnswerer(), ExtractiveAnswerer()])
            result = rag_agent.ask("Which pump is submersible?", searcher, chain)
            check(result.answered_by.startswith("extractive") and result.found, "both LLMs down -> extractive answer")
            check("Closest matching products" in result.answer, "extractive wording is plain, not an error")
    finally:
        groq._chat = original  # type: ignore[assignment]

    with Settings(gemini_api_key=None, groq_api_key=None):
        check([a.name for a in rag_agent.default_answerer().answerers] == ["extractive (no LLM)"], "no keys -> extractive only")
    with Settings(gemini_api_key="g", groq_api_key="q"):
        check([type(a).__name__ for a in rag_agent.default_answerer().answerers] == ["GeminiAnswerer", "GroqAnswerer", "ExtractiveAnswerer"], "full chain order")
    print("PASS RAG answers: Gemini -> Groq -> extractive; the question always gets an answer")


def test_embedding_fallback() -> None:
    embedder = BrokenEmbedder()
    searcher = HybridSearcher(docs(), embedder, embedder.embed_documents([d.text for d in docs()]))
    hits, used = searcher.search("submersible pump", k=2, mode="hybrid")
    check(used == "keyword" and hits and hits[0].doc.doc_id == "p1", f"failing query embedding -> keyword search ({used})")
    print("PASS search: failing query embedding degrades to keyword search")


def _mongo_available() -> bool:
    from pymongo import MongoClient

    try:
        MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500).admin.command("ping")
        return True
    except Exception:  # noqa: BLE001
        return False


def test_api_without_llm() -> None:
    if not _mongo_available():
        print("SKIP API fallback checks (MongoDB not reachable)")
        return
    from fastapi.testclient import TestClient
    from pymongo import MongoClient

    from app.api.routes.pipeline import get_row_extractor
    from app.main import app

    def offline_extractor(row, mappings):  # type: ignore[no-untyped-def]
        product = Product()
        product.identity.manufacturer_part_number = str(row.get("Mfr Part #") or "") or None
        product.identity.brand_name = str(row.get("Brand Name") or "") or None
        product.identity.manufacturer_name = str(row.get("Manufacturer") or "") or None
        product.identity.product_name = str(row.get("Item Description") or "") or None
        product.attributes = [ProductAttribute(label="Voltage", raw_value=str(row.get("Voltage") or ""), status=AttributeStatus.EXTRACTED)]
        return product

    MongoClient(settings.mongodb_uri).drop_database(TEST_DB)
    app.dependency_overrides[get_row_extractor] = lambda: offline_extractor
    try:
        with Settings(mongodb_database=TEST_DB, auth_enabled=False, gemini_api_key=None, groq_api_key=None), TestClient(app) as client:
            upload = {"file": (SAMPLE_FILE.name, io.BytesIO(SAMPLE_FILE.read_bytes()), "text/csv")}
            check(client.post("/api/pipeline/run", files=upload).status_code == 200, "offline run")
            asked = client.post("/api/ask", json={"question": "Which submersible pumps are there?"})
            check(asked.status_code == 200 and asked.json()["found"], f"/api/ask answers with no LLM: {asked.status_code}")
            agent = client.post("/api/agent", json={"question": "Which submersible pumps are there?"})
            body = agent.json()
            check(agent.status_code == 200 and body["fallback"] == "rag" and body["products"], f"/api/agent falls back to RAG: {agent.status_code}")
            check(body["answer"] and body["tool_calls"] == [], "fallback answer in the agent's shape")
    finally:
        app.dependency_overrides.clear()
        MongoClient(settings.mongodb_uri).drop_database(TEST_DB)
    print("PASS API: /api/ask and /api/agent answer (200) with no LLM available")


def test_llm_health() -> None:
    from fastapi.testclient import TestClient

    from app.api.routes import health
    from app.main import app

    calls: list[str] = []
    original = groq._chat

    def fake_chat(model: str, system: str, user: str, temperature: float) -> str:
        calls.append(model)
        return '{"ok": true}'

    groq._chat = fake_chat  # type: ignore[assignment]
    try:
        with TestClient(app) as client:
            with Settings(groq_api_key=None):
                health._llm_check.update(at=0.0, result=None)
                off = client.get("/health/llm").json()
                check(off["groq"]["configured"] is False and off["groq"]["ok"] is None and not calls, "no key -> not configured, no call")
            with Settings(groq_api_key="secret-test-key", groq_models="m1"):
                health._llm_check.update(at=0.0, result=None)
                first = client.get("/health/llm")
                second = client.get("/health/llm").json()
                check(first.json()["groq"] == {"configured": True, "ok": True, "model": "m1", "error": None, "models": ["m1"]}, f"key works: {first.json()}")
                check(len(calls) == 1 and second["groq"]["ok"], "second request served from cache (one real call)")
                check("secret-test-key" not in first.text, "the key never appears in the response")
    finally:
        groq._chat = original  # type: ignore[assignment]
        health._llm_check.update(at=0.0, result=None)
    print("PASS /health/llm: reports providers, one cached Groq call, key never shown")


def main() -> None:
    test_groq_json()
    test_model_discovery()
    test_extraction_fallback()
    test_answer_chain()
    test_embedding_fallback()
    test_api_without_llm()
    test_llm_health()
    print("All fallback validation checks passed.")


if __name__ == "__main__":
    main()
