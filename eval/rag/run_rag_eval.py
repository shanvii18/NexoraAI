"""
Evaluate "Ask your catalogue" (RAG) against hand-labelled questions.

Corpus: the 25 final products of the frozen extraction run
(results/eval_predictions.json passed through the rule engine), so no
extraction calls are needed. Questions: eval/rag/questions.json.

Measures
    retrieval  Recall@3, Recall@5 and MRR for keyword (BM25), semantic
               (embeddings), hybrid (RRF) and hybrid + numeric filters
               (what the app uses)
    answers    citation precision / recall on answerable questions, and
               abstention accuracy (says "not in the catalogue") on unanswerable ones

Writes
    results/rag_predictions.json  frozen embeddings and model answers
    results/rag_metrics.json      all metrics
    results/rag_metrics.md        the same as tables

Usage (Windows PowerShell, from the repo root):

    backend\\.venv\\Scripts\\python.exe eval\\rag\\run_rag_eval.py            # calls Gemini
    backend\\.venv\\Scripts\\python.exe eval\\rag\\run_rag_eval.py --rescore  # no API calls
    ... run_rag_eval.py --set heldout [--rescore]  # held-out questions -> results/rag_heldout_*
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

from app.core.config import settings  # noqa: E402
from app.rag.agent import AnswerDraft, GeminiAnswerer, ask  # noqa: E402
from app.rag.documents import CatalogueDoc, product_to_doc  # noqa: E402
from app.rag.filters import NumericFilter, parse_filters, parse_ranking, strip_filters  # noqa: E402
from app.rag.retrieval import GeminiEmbedder, HybridSearcher, SearchMode  # noqa: E402
from run_eval import apply_rules, load_source  # noqa: E402
from scoring import percentile  # noqa: E402

QUESTION_SETS = {
    "dev": (ROOT / "eval" / "rag" / "questions.json", "rag"),
    "heldout": (ROOT / "eval" / "rag" / "questions_heldout.json", "rag_heldout"),
}
QUESTIONS = QUESTION_SETS["dev"][0]
EXTRACTION_PREDICTIONS = ROOT / "results" / "eval_predictions.json"
RESULTS = ROOT / "results"
CONFIGS: list[tuple[str, SearchMode, bool]] = [
    ("keyword (BM25)", "keyword", False),
    ("semantic (embeddings)", "semantic", False),
    ("hybrid (RRF)", "hybrid", False),
    ("hybrid + numeric filters + sorting", "hybrid", True),
]
K_VALUES = (3, 5)


# ----------------------------------------------------------------- corpus


def corpus_products(corpus: dict[str, str]) -> list[tuple[str, dict[str, Any]]]:
    """
    Final products (AI + rules) from the frozen extraction run, keyed
    ``<prefix>:<source row>``. ``corpus`` maps prefix -> catalogue path.
    """
    saved = json.loads(EXTRACTION_PREDICTIONS.read_text(encoding="utf-8"))
    prefix_by_dataset = {Path(path).stem: prefix for prefix, path in corpus.items()}
    products: list[tuple[str, dict[str, Any]]] = []
    for dataset, prediction in sorted(saved["datasets"].items()):
        prefix = prefix_by_dataset[dataset]
        rows, mappings = load_source(corpus[prefix])
        for row in sorted(prediction["rows"], key=int):
            final, _ = apply_rules(prediction["rows"][row]["raw"], rows[row], mappings)
            products.append((f"{prefix}:{row}", final))
    return products


def build_corpus(question_file: dict[str, Any]) -> list[CatalogueDoc]:
    """The corpus products as RAG documents."""
    return [product_to_doc(pid, p) for pid, p in corpus_products(question_file["corpus"])]


# ----------------------------------------------------------------- frozen model I/O


def _key(kind: str, text: str) -> str:
    return f"{kind}:" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


class FrozenEmbedder:
    """Serves saved vectors; in live mode embeds (and records) anything missing."""

    def __init__(self, store: dict[str, list[float]], live: GeminiEmbedder | None) -> None:
        self.store, self.live = store, live
        self.model = live.model if live else "frozen"
        self.dimensions = live.dimensions if live else settings.embedding_dimensions

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        missing = [t for t in dict.fromkeys(texts) if _key("doc", t) not in self.store]
        if missing:
            if self.live is None:
                raise KeyError(f"{len(missing)} document embeddings not saved; run without --rescore")
            for text, vector in zip(missing, self.live.embed_documents(missing)):
                self.store[_key("doc", text)] = [round(x, 6) for x in vector]
        return [self.store[_key("doc", t)] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        key = _key("query", text)
        if key not in self.store:
            if self.live is None:
                raise KeyError(f"query embedding not saved for {text!r}; run without --rescore")
            self.store[key] = [round(x, 6) for x in self.live.embed_query(text)]
            time.sleep(0.7)  # stay well under the free tier's per-minute limit
        return self.store[key]


class RecordingAnswerer:
    """Calls Gemini and keeps every draft so the run can be re-scored offline."""

    def __init__(self) -> None:
        self.inner = GeminiAnswerer()
        self.name = self.inner.name
        self.drafts: list[dict[str, Any]] = []
        self.seconds = 0.0  # time spent inside Gemini answer calls only

    def generate(self, question, hits, filters, feedback=None, ranking=None) -> AnswerDraft:  # type: ignore[no-untyped-def]
        started = time.perf_counter()
        draft = self.inner.generate(question, hits, filters, feedback, ranking=ranking)
        self.seconds += time.perf_counter() - started
        self.name = self.inner.name
        self.drafts.append(draft.model_dump())
        return draft


class ReplayAnswerer:
    """Returns the saved drafts in order (no API call)."""

    def __init__(self, drafts: list[dict[str, Any]], name: str) -> None:
        self.drafts, self.name, self.calls = list(drafts), name, 0

    def generate(self, question, hits, filters, feedback=None, ranking=None) -> AnswerDraft:  # type: ignore[no-untyped-def]
        if self.calls >= len(self.drafts):
            raise RuntimeError(f"no saved answer #{self.calls + 1} for {question!r}")
        draft = AnswerDraft.model_validate(self.drafts[self.calls])
        self.calls += 1
        return draft


# ----------------------------------------------------------------- scoring


def _in_corpus(ids: Sequence[str], corpus_ids: set[str]) -> list[str]:
    return [i for i in ids if i in corpus_ids]


def retrieval_scores(ranked: Sequence[str], relevant: Sequence[str]) -> dict[str, float]:
    """Recall@k for K_VALUES and reciprocal rank of the first relevant id."""
    scores: dict[str, float] = {}
    for k in K_VALUES:
        scores[f"recall@{k}"] = len(set(ranked[:k]) & set(relevant)) / len(relevant)
    first = next((rank for rank, i in enumerate(ranked, start=1) if i in relevant), None)
    scores["mrr"] = 1.0 / first if first else 0.0
    return scores


def _mean(values: Sequence[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def evaluate_retrieval(
    questions: list[dict[str, Any]], searcher: HybridSearcher, corpus_ids: set[str]
) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for name, mode, use_filters in CONFIGS:
        per_question: dict[str, dict[str, float]] = {}
        for q in questions:
            relevant = _in_corpus(q.get("retrieval_relevant") or q["relevant"], corpus_ids)
            if not relevant:
                continue
            filters: list[NumericFilter] = parse_filters(q["question"]) if use_filters else []
            ranking = parse_ranking(q["question"]) if use_filters else None
            query = strip_filters(q["question"], filters) if filters else q["question"]
            hits, _ = searcher.search(
                query, k=max(K_VALUES), filters=filters, mode=mode, rank_by=ranking
            )
            per_question[q["id"]] = retrieval_scores([h.doc.doc_id for h in hits], relevant)
        results[name] = {
            metric: _mean([s[metric] for s in per_question.values()])
            for metric in [f"recall@{k}" for k in K_VALUES] + ["mrr"]
        } | {"questions": len(per_question), "per_question": per_question}
    return results


def score_answer(q: dict[str, Any], record: dict[str, Any], corpus_ids: set[str]) -> dict[str, Any]:
    """Per-question answer outcome."""
    cited = record["citations"]
    relevant = _in_corpus(q["relevant"], corpus_ids)
    unreachable = [i for i in q["relevant"] if i not in corpus_ids]
    if q["type"] == "unanswerable":
        return {"answerable": False, "abstained": not record["found"], "cited": cited}
    hit = set(cited) & set(relevant)
    return {
        "answerable": True,
        "found": record["found"],
        "cited": cited,
        "relevant_in_corpus": relevant,
        "unreachable": unreachable,
        "precision": len(hit) / len(cited) if cited else (1.0 if not relevant else 0.0),
        "recall": len(hit) / len(relevant) if relevant else 1.0,
        "exact": set(cited) == set(relevant),
    }


def summarize_answers(scored: dict[str, dict[str, Any]], records: dict[str, Any]) -> dict[str, Any]:
    answerable = [s for s in scored.values() if s["answerable"]]
    unanswerable = [s for s in scored.values() if not s["answerable"]]
    latencies = [r["latency_s"] for r in records.values() if r.get("latency_s") is not None]
    return {
        "answerable_questions": len(answerable),
        "citation_precision": _mean([s["precision"] for s in answerable]),
        "citation_recall": _mean([s["recall"] for s in answerable]),
        "exact_answer_set": _mean([1.0 if s["exact"] else 0.0 for s in answerable]),
        "unanswerable_questions": len(unanswerable),
        "abstention_accuracy": _mean([1.0 if s["abstained"] else 0.0 for s in unanswerable]),
        "ungrounded_answers": sum(1 for r in records.values() if not r["grounded"]),
        "citations_removed_by_guard": sum(len(r["removed_citations"]) for r in records.values()),
        "retries": sum(max(0, r["attempts"] - 1) for r in records.values()),
        "llm_calls": sum(r["attempts"] for r in records.values()),
        "answered_without_llm": sum(1 for r in records.values() if r["attempts"] == 0),
        "latency_p50_s": percentile(latencies, 50),
        "latency_p95_s": percentile(latencies, 95),
    }


# ----------------------------------------------------------------- report


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def to_markdown(metrics: dict[str, Any]) -> str:
    lines = [
        f"# Ask your catalogue: RAG evaluation ({metrics['question_set']} questions)",
        "",
        f"Generated {metrics['generated_at']} at commit `{metrics['git_commit']}` · "
        f"answer model {metrics['answer_model']} · embeddings {metrics['embedding_model']} "
        f"({metrics['embedding_dimensions']} dims) · corpus {metrics['corpus_size']} products · "
        f"{metrics['questions']} hand-labelled questions",
        "",
        "## Retrieval",
        "",
        "| Retriever | Recall@3 | Recall@5 | MRR |",
        "|---|---|---|---|",
    ]
    for name, row in metrics["retrieval"].items():
        lines.append(f"| {name} | {_pct(row['recall@3'])} | {_pct(row['recall@5'])} | {row['mrr']:.3f} |")
    a = metrics["answers"]
    lines += [
        "",
        "## Answers (full LangGraph workflow)",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Citation precision (answerable, n={a['answerable_questions']}) | {_pct(a['citation_precision'])} |",
        f"| Citation recall | {_pct(a['citation_recall'])} |",
        f"| Exact product set | {_pct(a['exact_answer_set'])} |",
        f"| Abstained correctly (unanswerable, n={a['unanswerable_questions']}) | {_pct(a['abstention_accuracy'])} |",
        f"| Citations removed by the grounding guard | {a['citations_removed_by_guard']} |",
        f"| Ungrounded answers | {a['ungrounded_answers']} |",
        f"| LLM calls / retries / answered by rules alone | {a['llm_calls']} / {a['retries']} / {a['answered_without_llm']} |",
        f"| Gemini answer latency p50 / p95 | {a['latency_p50_s']} s / {a['latency_p95_s']} s |",
        "",
        "## Per question",
        "",
        "| Id | Type | Question | Cited | Expected (in corpus) | Result |",
        "|---|---|---|---|---|---|",
    ]
    for q in metrics["per_question"]:
        s = q["score"]
        if s["answerable"]:
            result = "exact" if s["exact"] else f"P {s['precision']:.2f} / R {s['recall']:.2f}"
            if s["unreachable"]:
                result += f" (not in corpus: {', '.join(s['unreachable'])})"
            expected = ", ".join(s["relevant_in_corpus"]) or "none"
        else:
            result = "abstained" if s["abstained"] else "**answered anyway**"
            expected = "should abstain"
        lines.append(
            f"| {q['id']} | {q['type']} | {q['question']} | {', '.join(s['cited']) or 'none'} | {expected} | {result} |"
        )
    lines.append("")
    return "\n".join(lines)


def _git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--rescore", action="store_true", help="Reuse saved embeddings and answers")
    parser.add_argument("--set", choices=sorted(QUESTION_SETS), default="dev",
                        help="dev (used while building) or heldout (never used for tuning)")
    args = parser.parse_args()

    question_path, prefix = QUESTION_SETS[args.set]
    predictions_path = RESULTS / f"{prefix}_predictions.json"
    question_file = json.loads(question_path.read_text(encoding="utf-8"))
    questions: list[dict[str, Any]] = question_file["questions"]
    docs = build_corpus(question_file)
    corpus_ids = {d.doc_id for d in docs}

    if args.rescore:
        saved = json.loads(predictions_path.read_text(encoding="utf-8"))
        meta, store, answers = saved["meta"], saved["embeddings"], saved["answers"]
        embedder = FrozenEmbedder(store, live=None)
    else:
        if not settings.gemini_api_key:
            print("GEMINI_API_KEY is not set (backend/.env). Use --rescore to reuse saved results.")
            return 2
        store, answers = {}, {}
        embedder = FrozenEmbedder(store, live=GeminiEmbedder())
        meta = {}

    searcher = HybridSearcher(docs, embedder, embedder.embed_documents([d.text for d in docs]))
    retrieval = evaluate_retrieval(questions, searcher, corpus_ids)

    records: dict[str, Any] = {}
    for q in questions:
        if args.rescore:
            saved_answer = answers[q["id"]]
            answerer: Any = ReplayAnswerer(saved_answer["drafts"], meta["answer_model"])
        else:
            answerer = RecordingAnswerer()
            print(f"{q['id']}: {q['question']}", flush=True)
        result = ask(q["question"], searcher, answerer)
        record = {
            "found": result.found,
            "grounded": result.grounded,
            "citations": [c["id"] for c in result.citations],
            "retrieved": [r["id"] for r in result.retrieved],
            "removed_citations": result.removed_citations,
            "attempts": result.attempts,
            "answer": result.answer,
            # LLM answer time only; None when the graph answered without the LLM.
            "latency_s": answers[q["id"]]["latency_s"]
            if args.rescore
            else (round(answerer.seconds, 2) if result.attempts else None),
        }
        records[q["id"]] = record
        if not args.rescore:
            answers[q["id"]] = {
                "drafts": answerer.drafts,
                "latency_s": record["latency_s"],
                "retrieved": record["retrieved"],
            }
            meta.setdefault("answer_model", answerer.name)
            time.sleep(4.0)  # free tier: stay well under the requests-per-minute limit
        elif saved_answer["retrieved"] != record["retrieved"]:
            print(f"warning: {q['id']} retrieval differs from the saved run", file=sys.stderr)

    if not args.rescore:
        meta = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "git_commit": _git_commit(),
            "answer_model": meta.get("answer_model", settings.gemini_model),
            "embedding_model": embedder.model,
            "embedding_dimensions": embedder.dimensions,
        }
        predictions_path.write_text(
            json.dumps({"meta": meta, "embeddings": store, "answers": answers}, ensure_ascii=False)
            + "\n",
            encoding="utf-8",
            newline="\n",
        )

    scored = {q["id"]: score_answer(q, records[q["id"]], corpus_ids) for q in questions}
    metrics = {
        **meta,
        "question_set": args.set,
        "corpus_size": len(docs),
        "questions": len(questions),
        "retrieval": retrieval,
        "answers": summarize_answers(scored, records),
        "per_question": [
            {"id": q["id"], "type": q["type"], "question": q["question"], "score": scored[q["id"]],
             "answer": records[q["id"]]["answer"]}
            for q in questions
        ],
    }
    (RESULTS / f"{prefix}_metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    (RESULTS / f"{prefix}_metrics.md").write_text(to_markdown(metrics), encoding="utf-8", newline="\n")
    print(to_markdown(metrics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
