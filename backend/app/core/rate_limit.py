"""
In-memory sliding-window rate limiting per client IP.

Why: /api/ask and /api/pipeline/run call Gemini, and the public demo runs on
a free quota that one script could exhaust in minutes.

Trade-off: counters live in this process, so they reset on restart and are
not shared between replicas. That fits one free Render instance; several
instances would need a shared store such as Redis.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import HTTPException, Request

from app.core.config import settings


class SlidingWindowLimiter:
    """At most ``limit`` events per ``window_s`` seconds for each key."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str, limit: int, window_s: float, now: float | None = None) -> float | None:
        """Record one event. Returns None if allowed, else seconds until a slot frees."""
        now = time.monotonic() if now is None else now
        events = self._events[key]
        while events and events[0] <= now - window_s:
            events.popleft()
        if len(events) >= limit:
            return events[0] + window_s - now
        events.append(now)
        return None

    def reset(self) -> None:
        self._events.clear()


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    """
    The caller's IP. Behind a trusted proxy, the LAST X-Forwarded-For entry is
    the one the proxy itself added; earlier entries can be forged by the client.
    """
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            return parts[-1]
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, limit_setting: str, window_s: float) -> Callable[[Request], None]:
    """FastAPI dependency: 429 with Retry-After once the limit is reached."""

    def dependency(request: Request) -> None:
        limit = int(getattr(settings, limit_setting))
        if limit <= 0:
            return
        wait = limiter.hit(f"{bucket}:{client_ip(request)}", limit, window_s)
        if wait is not None:
            raise HTTPException(
                status_code=429,
                detail=f"Too many requests. Try again in {int(wait) + 1} s.",
                headers={"Retry-After": str(int(wait) + 1)},
            )

    return dependency
