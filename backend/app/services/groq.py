"""
Groq as a backup LLM provider (free tier, OpenAI-compatible API).

Used only when Gemini fails: quota exhausted, overloaded, key missing or
rejected. Groq has no response-schema feature like Gemini, so we use JSON
mode, put the Pydantic JSON Schema in the prompt and validate the reply with
the same Pydantic model. Invalid output raises, it is never patched up.

Configure with GROQ_API_KEY (console.groq.com, free). Off when unset.
"""

from __future__ import annotations

import json
import logging
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings

logger = logging.getLogger("nexora.groq")

ModelT = TypeVar("ModelT", bound=BaseModel)


class GroqError(RuntimeError):
    """Groq is not configured, or every Groq model failed."""


def groq_available() -> bool:
    return bool(settings.groq_api_key)


def _chat(model: str, system: str, user: str, temperature: float) -> str:
    response = httpx.post(
        f"{settings.groq_base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {settings.groq_api_key}"},
        json={
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "temperature": temperature,
        },
        timeout=settings.groq_request_timeout_s,
    )
    response.raise_for_status()
    return str(response.json()["choices"][0]["message"]["content"])


def groq_json(instructions: str, user: str, schema: type[ModelT], temperature: float = 0.1) -> tuple[ModelT, str]:
    """
    Ask Groq for one JSON object that validates as ``schema``.
    Tries each model in ``settings.groq_model_chain``; returns (object, model).
    """
    if not groq_available():
        raise GroqError("GROQ_API_KEY is not configured.")
    system = (
        f"{instructions}\n\nReply with ONE JSON object only, no prose, that validates against this JSON Schema:\n"
        f"{json.dumps(schema.model_json_schema(), separators=(',', ':'))}"
    )
    last_error: Exception | None = None
    for model in settings.groq_model_chain:
        try:
            text = _chat(model, system, user, temperature)
            return schema.model_validate_json(text), model
        except httpx.HTTPStatusError as exc:
            last_error = exc
            if exc.response.status_code in (401, 403):
                raise GroqError(f"Groq rejected the API key (HTTP {exc.response.status_code}).") from exc
            logger.info("Groq %s failed: HTTP %s", model, exc.response.status_code)
        except (httpx.HTTPError, ValidationError, KeyError, ValueError) as exc:
            last_error = exc
            logger.info("Groq %s failed: %s", model, str(exc)[:200])
    raise GroqError(f"Every Groq model failed: {last_error}") from last_error
