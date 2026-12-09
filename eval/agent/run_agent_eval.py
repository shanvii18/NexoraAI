"""
Evaluate the catalogue agent, with RAG alone as the baseline.

Both systems answer the same 16 hand-labelled multi-step questions
(eval/agent/questions.json) over the same 25-product corpus as eval/rag.
A question counts as correct only if every check in its gold passes:

    count     the number asked for (the count field, or the number in the text)
    ids       exactly the right set of cited products
    contains  words the answer must include (e.g. a brand name)
    found     false for questions the catalogue cannot answer (price, stock)

Writes results/agent_predictions.json (every model turn, frozen),
results/agent_metrics.json and results/agent_metrics.md.

Usage (Windows PowerShell, from the repo root):

    backend\\.venv\\Scripts\\python.exe eval\\agent\\run_agent_eval.py            # calls Gemini
    backend\\.venv\\Scripts\\python.exe eval\\agent\\run_agent_eval.py --rescore  # no API calls
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "eval" / "rag"))

from app.agent.graph import GeminiAgentModel, ModelTurn, run_agent  # noqa: E402
from app.agent.tools import CatalogueTools  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.rag.agent import ask  # noqa: E402
from app.rag.retrieval import GeminiEmbedder  # noqa: E402
from run_rag_eval import (  # noqa: E402
    FrozenEmbedder,
    RecordingAnswerer,
    ReplayAnswerer,
    _git_commit,
    corpus_products,
)
from scoring import percentile  # noqa: E402

QUESTIONS = ROOT / "eval" / "agent" / "questions.json"
RAG_QUESTIONS = ROOT / "eval" / "rag" / "questions.json"
RESULTS = ROOT / "results"
PREDICTIONS = RESULTS / "agent_predictions.json"


class RecordingAgentModel:
    """Live Gemini; keeps every turn (calls + text) for offline replay."""

    def __init__(self) -> None:
        self.inner = GeminiAgentModel()
        self.name = self.inner.name
        self.turns: list[dict[str, Any]] = []
        self.seconds = 0.0

    def respond(self, messages: list[dict[str, Any]]) -> ModelTurn:
        started = time.perf_counter()
        turn = self.inner.respond(messages)
        self.seconds += time.perf_counter() - started
        self.name = self.inner.name
        self.turns.append({"calls": [[n, a] for n, a in turn.calls], "text": turn.text})
        time.sleep(2.0)  # free tier: stay under the requests-per-minute limit
        return turn


class ReplayAgentModel:
    """Serves saved turns in order; tools still run for real."""

    def __init__(self, turns: list[dict[str, Any]], name: str) -> None:
        self.turns, self.name, self.index = turns, name, 0

    def respond(self, messages: list[dict[str, Any]]) -> ModelTurn:
        if self.index >= len(self.turns):
            raise RuntimeError("replay ran out of saved model turns")
        turn = self.turns[self.index]
        self.index += 1
        return ModelTurn(calls=[(n, a) for n, a in turn["calls"]], text=turn["text"])


def _number_in(text: str, value: int) -> bool:
    return re.search(rf"(?<![\d.]){value}(?![\d.])", text) is not None


def score(gold: dict[str, Any], answer: str, ids: list[str], found: bool, count: int | None) -> dict[str, Any]:
    """Run every check present in the gold; correct only if all pass."""
    checks: dict[str, bool] = {}
    if gold.get("found") is False:
        checks["refused"] = not found
    else:
        checks["found"] = found
    if "count" in gold:
        checks["count"] = count == gold["count"] or _number_in(answer, gold["count"])
    if "ids" in gold:
        checks["ids"] = set(ids) == set(gold["ids"])
    for word in gold.get("contains", []):
        checks[f"contains '{word}'"] = word.lower() in answer.lower()
    return {"correct": all(checks.values()), "checks": checks}


def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "n/a"


def to_markdown(metrics: dict[str, Any]) -> str:
    a, r = metrics["agent"], metrics["rag_baseline"]
    lines = [
        "# Catalogue agent evaluation (with RAG as the baseline)",
        "",
        f"Generated {metrics['generated_at']} at commit `{metrics['git_commit']}` · model "
        f"{metrics['model']} · {metrics['questions']} hand-labelled questions · corpus "
        f"{metrics['corpus_size']} products",
        "",
        "| Metric | RAG only | Agent (tools) |",
        "|---|---|---|",
        f"| Questions fully correct | {r['correct']}/{r['total']} ({_pct(r['correct'], r['total'])}) | "
        f"{a['correct']}/{a['total']} ({_pct(a['correct'], a['total'])}) |",
        f"| LLM calls in total | {r['llm_calls']} | {a['llm_calls']} |",
        f"| Median Gemini time per question | {r['latency_p50_s']} s | {a['latency_p50_s']} s |",
        f"| Tool calls per question (mean) | - | {a['mean_tool_calls']} |",
        f"| Runs that hit the step limit | - | {a['unfinished']} |",
        f"| Cited ids removed by the grounding check | {r['removed_ids']} | {a['removed_ids']} |",
        "",
        "## By question type (correct / total)",
        "",
        "| Type | RAG only | Agent |",
        "|---|---|---|",
    ]
    for kind in sorted(metrics["by_type"]):
        row = metrics["by_type"][kind]
        lines.append(f"| {kind} | {row['rag']}/{row['total']} | {row['agent']}/{row['total']} |")
    lines += ["", "## Per question", "", "| Id | Question | RAG | Agent | Agent tools used | Failed checks (agent) |", "|---|---|---|---|---|---|"]
    for q in metrics["per_question"]:
        failed = ", ".join(k for k, ok in q["agent"]["score"]["checks"].items() if not ok) or "-"
        tools = " → ".join(t["tool"] for t in q["agent"]["tool_calls"]) or "-"
        lines.append(
            f"| {q['id']} | {q['question']} | {'✓' if q['rag']['score']['correct'] else '✗'} | "
            f"{'✓' if q['agent']['score']['correct'] else '✗'} | {tools} | {failed} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--rescore", action="store_true", help="Replay saved model turns (no API calls)")
    args = parser.parse_args()

    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    corpus = json.loads(RAG_QUESTIONS.read_text(encoding="utf-8"))["corpus"]
    products = corpus_products(corpus)

    if args.rescore:
        saved = json.loads(PREDICTIONS.read_text(encoding="utf-8"))
        meta, store, runs = saved["meta"], saved["embeddings"], saved["runs"]
        embedder = FrozenEmbedder(store, live=None)
    else:
        if not settings.gemini_api_key:
            print("GEMINI_API_KEY is not set (backend/.env). Use --rescore.")
            return 2
        store, runs, meta = {}, {}, {}
        embedder = FrozenEmbedder(store, live=GeminiEmbedder())

    texts = [CatalogueTools(products).docs[pid].text for pid, _ in products]
    tools = CatalogueTools(products, embedder, embedder.embed_documents(texts))

    per_question: list[dict[str, Any]] = []
    for q in questions:
        if args.rescore:
            agent_model: Any = ReplayAgentModel(runs[q["id"]]["agent_turns"], meta["model"])
            answerer: Any = ReplayAnswerer(runs[q["id"]]["rag_drafts"], meta["model"])
        else:
            print(f"{q['id']}: {q['question']}", flush=True)
            agent_model, answerer = RecordingAgentModel(), RecordingAnswerer()

        agent = run_agent(q["question"], tools, agent_model)
        rag = ask(q["question"], tools.searcher, answerer)
        rag_ids = [c["id"] for c in rag.citations]

        if not args.rescore:
            runs[q["id"]] = {
                "agent_turns": agent_model.turns,
                "agent_seconds": round(agent_model.seconds, 2),
                "rag_drafts": answerer.drafts,
                "rag_seconds": round(answerer.seconds, 2) if rag.attempts else None,
            }
            meta.setdefault("model", agent_model.name)
            time.sleep(2.0)

        per_question.append(
            {
                "id": q["id"],
                "type": q["type"],
                "question": q["question"],
                "agent": {
                    "answer": agent.answer,
                    "ids": agent.product_ids,
                    "count": agent.count,
                    "found": agent.found,
                    "removed_ids": agent.removed_ids,
                    "tool_calls": agent.tool_calls,
                    "steps": agent.steps,
                    "finished": agent.finished,
                    "score": score(q, agent.answer, agent.product_ids, agent.found, agent.count),
                },
                "rag": {
                    "answer": rag.answer,
                    "ids": rag_ids,
                    "found": rag.found,
                    "removed_ids": rag.removed_citations,
                    "llm_calls": rag.attempts,
                    "score": score(q, rag.answer, rag_ids, rag.found, None),
                },
            }
        )

    if not args.rescore:
        meta = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "git_commit": _git_commit(),
            "model": meta.get("model", settings.gemini_model),
        }
        PREDICTIONS.write_text(
            json.dumps({"meta": meta, "embeddings": store, "runs": runs}, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )

    total = len(per_question)
    by_type: dict[str, dict[str, int]] = {}
    for q in per_question:
        row = by_type.setdefault(q["type"], {"total": 0, "agent": 0, "rag": 0})
        row["total"] += 1
        row["agent"] += q["agent"]["score"]["correct"]
        row["rag"] += q["rag"]["score"]["correct"]
    metrics = {
        **meta,
        "questions": total,
        "corpus_size": len(products),
        "agent": {
            "total": total,
            "correct": sum(q["agent"]["score"]["correct"] for q in per_question),
            "llm_calls": sum(q["agent"]["steps"] for q in per_question),
            "mean_tool_calls": round(sum(len(q["agent"]["tool_calls"]) for q in per_question) / total, 2),
            "unfinished": sum(not q["agent"]["finished"] for q in per_question),
            "removed_ids": sum(len(q["agent"]["removed_ids"]) for q in per_question),
            "latency_p50_s": percentile([runs[q["id"]]["agent_seconds"] for q in per_question], 50),
        },
        "rag_baseline": {
            "total": total,
            "correct": sum(q["rag"]["score"]["correct"] for q in per_question),
            "llm_calls": sum(q["rag"]["llm_calls"] for q in per_question),
            "removed_ids": sum(len(q["rag"]["removed_ids"]) for q in per_question),
            "latency_p50_s": percentile(
                [runs[q["id"]]["rag_seconds"] for q in per_question if runs[q["id"]]["rag_seconds"] is not None], 50
            ),
        },
        "by_type": by_type,
        "per_question": per_question,
    }
    (RESULTS / "agent_metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    (RESULTS / "agent_metrics.md").write_text(to_markdown(metrics), encoding="utf-8", newline="\n")
    print(to_markdown(metrics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
