"""
Save a read-only copy of the live catalogue to public/snapshot.json.

The site shows this copy instantly while the free API wakes from sleep
(20-60 s on Render's free plan), then swaps in live data. Re-run after the
catalogue changes:

    backend\.venv\Scripts\python.exe scripts\make_snapshot.py
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = os.environ.get("API_URL", "https://nexora-api-url2.onrender.com").rstrip("/")
OUT = Path(__file__).resolve().parents[1] / "public" / "snapshot.json"


def get(path: str) -> object:
    for attempt in range(8):  # the API may be asleep: retry for ~2 minutes
        try:
            with urllib.request.urlopen(f"{API}{path}", timeout=60) as response:
                return json.load(response)
        except Exception as exc:  # 502 while waking, timeouts
            print(f"{path}: attempt {attempt + 1} failed ({exc}); retrying", file=sys.stderr)
            time.sleep(15)
    raise SystemExit(f"{path}: API did not answer")


def main() -> None:
    snapshot = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": API,
        "products": get("/api/products?limit=500"),
        "stats": get("/api/stats"),
    }
    OUT.write_text(json.dumps(snapshot, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB, {len(snapshot['products'])} products)")


if __name__ == "__main__":
    main()
