"""
Validation script for the SQL analytics layer.

Checks, on every database given:
- ``alembic upgrade head`` creates exactly the schema in app.analytics.schema
  (no drift), and ``downgrade base`` removes it;
- the Mongo -> SQL sync flattens products correctly and is idempotent;
- every query in sql/analytics.sql runs and returns the expected answers for
  a small hand-built catalogue.

Always runs on a temporary SQLite file. Also runs on PostgreSQL when
ANALYTICS_TEST_DATABASE_URL is set (CI provides a postgres service).

Run from the backend directory:
    python tests/validate_analytics.py
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from alembic import command  # noqa: E402
from alembic.autogenerate import compare_metadata  # noqa: E402
from alembic.config import Config  # noqa: E402
from alembic.migration import MigrationContext  # noqa: E402
from sqlalchemy import Engine, create_engine, inspect, text  # noqa: E402

from app.analytics.schema import metadata  # noqa: E402
from app.analytics.sync import flatten, sync_products, table_counts  # noqa: E402

SQL_FILE = REPO_ROOT / "sql" / "analytics.sql"


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)


def load_queries(path: Path = SQL_FILE) -> dict[str, str]:
    """Split sql/analytics.sql on its ``-- name:`` markers."""
    queries: dict[str, str] = {}
    for block in re.split(r"^-- name:\s*", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
        name, _, body = block.partition("\n")
        queries[name.strip()] = body.strip().rstrip(";")
    return queries


def product(pid: str, brand: str | None, status: str, confidence: float | None, needs_review: bool, **extra: Any) -> dict[str, Any]:
    return {
        "product_id": pid,
        "run_id": "run-1",
        "identity": {"brand_name": brand, "product_name": f"Product {pid}", "manufacturer_part_number": f"MPN-{pid}"},
        "quality": {
            "validation_status": status,
            "confidence_score": confidence,
            "human_review_required": needs_review,
            "missing_fields": extra.get("missing", []),
            "validation_errors": extra.get("errors", []),
            "warnings": extra.get("warnings", []),
        },
        "attributes": extra.get("attributes", []),
        "source": {"source_file": "test.csv", "source_row": int(pid[1:])},
        "physical_specifications": {"weight": extra.get("weight"), "weight_uom": "kg" if extra.get("weight") else None},
        "review": extra.get("review"),
        "ingested_at": datetime(2026, 12, 10, tzinfo=timezone.utc),
    }


VOLT = {"label": "Voltage", "raw_value": "230V", "value": "230", "normalized_value": "230 V", "uom": "V", "status": "EXTRACTED", "confidence": 0.95, "is_valid": True}
POWER = {"label": "Power", "raw_value": "1.5kW", "value": "1.5", "uom": "kW", "status": "EXTRACTED", "confidence": 0.8, "is_valid": True}
POWER_RATING = {**POWER, "label": "Power Rating"}  # standardizes to "Power"
EMPTY = {"label": "Pressure", "raw_value": None, "value": None, "status": "MISSING"}

CATALOGUE = [
    product("p1", "Acme", "VALID", 0.95, False, attributes=[VOLT, POWER], weight=12.5),
    product("p2", "Acme", "VALID", 0.92, False, attributes=[VOLT]),
    product("p3", "Acme", "NEEDS_REVIEW", 0.55, True, attributes=[EMPTY], missing=["manufacturer_name"],
            review={"action": "approve", "reviewed_by": "rev@example.com", "reviewed_at": "2026-12-10T09:00:00Z"}),
    product("p4", "Brightline", "WARNING", 0.75, True, attributes=[POWER_RATING], warnings=["Temperature unit not recognised"]),
    product("p5", None, "NEEDS_REVIEW", None, True, missing=["manufacturer_name", "brand_name"]),
]


def check_flatten() -> None:
    row, attrs, issues = flatten(CATALOGUE[2])
    check(row["part_number"] == "MPN-p3" and row["review_action"] == "approve", "flatten: identity and review copied")
    check(row["reviewed_at"] == datetime(2026, 12, 10, 9, tzinfo=timezone.utc), "flatten: ISO review time parsed")
    check([a["position"] for a in attrs] == [0] and attrs[0]["label"] == "Pressure", "flatten: attributes keep order")
    check(flatten(CATALOGUE[3])[1][0]["canonical_label"] == "Power", "flatten: label standardized, raw label kept")
    check(issues == [{"product_id": "p3", "kind": "missing_field", "detail": "manufacturer_name"}], "flatten: issues by kind")
    print("PASS flatten: product, attributes and issues")


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def check_migrations(engine: Engine, url: str) -> None:
    config = alembic_config(url)
    command.downgrade(config, "base")  # clean slate if a previous run left tables
    command.upgrade(config, "head")
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), metadata)
    check(diff == [], f"migration matches schema.py (diff: {diff})")
    command.downgrade(config, "base")
    remaining = set(inspect(engine).get_table_names()) - {"alembic_version"}
    check(not remaining & {"products", "product_attributes", "product_issues"}, "downgrade removes the tables")
    command.upgrade(config, "head")
    print(f"PASS [{engine.dialect.name}] alembic upgrade == schema.py, downgrade works")


def check_sync(engine: Engine) -> None:
    check(sync_products(engine, CATALOGUE) == 5, "sync writes 5 products")
    first = table_counts(engine)
    check(first == {"products": 5, "product_attributes": 5, "product_issues": 4}, f"row counts: {first}")
    changed = dict(CATALOGUE[1], quality={**CATALOGUE[1]["quality"], "validation_status": "WARNING"})
    sync_products(engine, [*CATALOGUE[:1], changed, *CATALOGUE[2:]])
    check(table_counts(engine) == first, "re-sync replaces rows instead of duplicating")
    with engine.connect() as conn:
        status = conn.execute(text("SELECT validation_status FROM products WHERE product_id = 'p2'")).scalar_one()
    check(status == "WARNING", "re-sync updates changed fields")
    sync_products(engine, CATALOGUE)
    print(f"PASS [{engine.dialect.name}] sync is idempotent and updates in place")


def rows(engine: Engine, sql: str) -> list[tuple[Any, ...]]:
    with engine.connect() as conn:
        return [tuple(float(v) if hasattr(v, "is_finite") else v for v in r) for r in conn.execute(text(sql))]


def check_queries(engine: Engine) -> None:
    queries = load_queries()
    expected_names = {"status_by_brand", "attribute_fill_rate", "top_issues", "confidence_bands", "review_activity", "review_backlog", "label_spellings", "brand_spellings"}
    check(set(queries) == expected_names, f"queries in analytics.sql: {sorted(queries)}")

    check(
        rows(engine, queries["status_by_brand"])
        == [("Acme", 3, 2, 1, 0, 66.7), ("Brightline", 1, 0, 0, 1, 0.0), ("(no brand)", 1, 0, 1, 0, 0.0)],
        "status_by_brand",
    )
    check(rows(engine, queries["attribute_fill_rate"]) == [("Power", 2, 40.0), ("Voltage", 2, 40.0)], "attribute_fill_rate merges spellings, skips empty values")
    check(rows(engine, queries["label_spellings"]) == [("Power", 2, "Power", "Power Rating")], "label_spellings")
    check(rows(engine, queries["brand_spellings"]) == [], "brand_spellings: no manufacturer has two brand spellings")
    issues = rows(engine, queries["top_issues"])
    check(issues[0] == ("missing_field", "manufacturer_name", 2) and len(issues) == 3, f"top_issues: {issues}")
    bands = {r[0]: r[1:] for r in rows(engine, queries["confidence_bands"])}
    check(
        bands == {"high (>= 0.9)": (2, 0), "low (< 0.7)": (1, 1), "medium (0.7-0.9)": (1, 1), "unknown": (1, 1)},
        f"confidence_bands: {bands}",
    )
    check(rows(engine, queries["review_activity"]) == [("rev@example.com", "approve", 1)], "review_activity")
    backlog = [r[0] for r in rows(engine, queries["review_backlog"])]
    check(backlog == ["p4", "p5"], f"review_backlog excludes reviewed, lowest confidence first, unknown last: {backlog}")
    print(f"PASS [{engine.dialect.name}] all {len(queries)} queries in sql/analytics.sql return the expected answers")


def run_on(url: str) -> None:
    engine = create_engine(url)
    try:
        check_migrations(engine, url)
        check_sync(engine)
        check_queries(engine)
    finally:
        engine.dispose()


def main() -> None:
    check_flatten()
    with tempfile.TemporaryDirectory() as tmp:
        run_on(f"sqlite:///{Path(tmp) / 'analytics.db'}")
    postgres_url = os.environ.get("ANALYTICS_TEST_DATABASE_URL")
    if postgres_url:
        run_on(postgres_url)
    else:
        print("SKIP PostgreSQL (set ANALYTICS_TEST_DATABASE_URL to run it)")
    print("All analytics validation checks passed.")


if __name__ == "__main__":
    main()
