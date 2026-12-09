"""Optional LangSmith tracing (free Developer plan), configured from settings."""

from __future__ import annotations

import os

from app.core.config import settings


def configure_tracing() -> bool:
    """
    Export LangSmith settings to the environment, where LangChain/LangGraph
    read them. Returns True when tracing is on. Off unless both
    LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set.
    """
    if not (settings.langsmith_tracing and settings.langsmith_api_key):
        return False
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
    return True
