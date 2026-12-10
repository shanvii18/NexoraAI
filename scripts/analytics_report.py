"""
Run sql/analytics.sql over the evaluated catalogue and write the answers.

Takes the 25 products from the frozen extraction run (the same corpus the
RAG and agent evaluations use; no API calls), syncs them into a SQLite
database created by the Alembic migration, and runs every query in
sql/analytics.sql.

Usage (PowerShell, from the repo root):
    backend\\.venv\\Scripts\\python.exe scripts\\analytics_report.py

Output: results/analytics_report.md
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tests"))
sys.path.insert(0, str(ROOT / "eval" / "rag"))
sys.path.insert(0, str(ROOT / "eval"))

from alembic import command  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app.analytics.sync import sync_products, table_counts  # noqa: E402
from run_rag_eval import corpus_products  # noqa: E402
from validate_analytics import alembic_config, load_queries  # noqa: E402

QUESTIONS = ROOT / "eval" / "rag" / "questions.json"
OUTPUT = ROOT / "results" / "analytics_report.md"


def cell(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value).replace("|", "\\|")


def main() -> None:
    corpus = json.loads(QUESTIONS.read_text(encoding="utf-8"))["corpus"]
    documents = [{"product_id": pid, **product} for pid, product in corpus_products(corpus)]

    lines = [
        "# Catalogue analytics (sql/analytics.sql)",
        "",
        f"The {len(documents)} products of the frozen extraction run (riverside + harbor catalogues), synced into SQL by "
        "`app.analytics.sync` after `alembic upgrade head`. Deterministic: no API calls.",
        "",
        "Re-run: `backend\\.venv\\Scripts\\python.exe scripts\\analytics_report.py`",
    ]
    with tempfile.TemporaryDirectory() as tmp:
        url = f"sqlite:///{Path(tmp) / 'report.db'}"
        command.upgrade(alembic_config(url), "head")
        engine = create_engine(url)
        sync_products(engine, documents)
        counts = table_counts(engine)
        lines += ["", "Rows: " + ", ".join(f"{name} {n}" for name, n in counts.items()) + "."]
        with engine.connect() as conn:
            for name, sql in load_queries().items():
                result = conn.execute(text(sql))
                columns = list(result.keys())
                lines += ["", f"## {name}", "", "| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
                lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in result]
        engine.dispose()
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
