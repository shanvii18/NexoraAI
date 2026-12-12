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


# Model ids that are not general chat models (speech, safety classifiers, ...).
_NOT_CHAT = ("whisper", "tts", "guard", "embed", "orpheus", "playai", "distil", "compound")
# Preference order when we have to pick from Groq's live model list.
_PREFERENCE = ("llama-4", "gpt-oss-120b", "70b", "versatile", "gpt-oss", "qwen", "llama", "instant")

_discovered: list[str] | None = None


def _error_detail(exc: httpx.HTTPStatusError) -> str:
    """Groq's own error message (e.g. 'model ... does not exist'); never contains the key."""
    try:
        return str(exc.response.json()["error"]["message"])[:200]
    except Exception:  # noqa: BLE001
        return f"HTTP {exc.response.status_code}"


def discover_models() -> list[str]:
    """
    Chat models currently offered to this key (GET /models), best first.
    Cached per process. Used when every configured model is unknown (404),
    because Groq retires model ids over time.
    """
    global _discovered
    if _discovered is None:
        response = httpx.get(
            f"{settings.groq_base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            timeout=settings.groq_request_timeout_s,
        )
        response.raise_for_status()
        ids = [str(m["id"]) for m in response.json().get("data", []) if m.get("active", True)]
        chat = [i for i in ids if not any(word in i.lower() for word in _NOT_CHAT)]

        def rank(model_id: str) -> tuple[int, str]:
            lowered = model_id.lower()
            return (next((n for n, word in enumerate(_PREFERENCE) if word in lowered), len(_PREFERENCE)), model_id)

        _discovered = sorted(chat, key=rank)
        logger.info("Groq models discovered: %s", ", ".join(_discovered[:6]))
    return _discovered


def groq_json(instructions: str, user: str, schema: type[ModelT], temperature: float = 0.1) -> tuple[ModelT, str]:
    """
    Ask Groq for one JSON object that validates as ``schema``.
    Tries each model in ``settings.groq_model_chain``; if every one of them is
    unknown to Groq (404, retired), tries up to 3 models from Groq's live
    model list. Returns (object, model).
    """
    if not groq_available():
        raise GroqError("GROQ_API_KEY is not configured.")
    system = (
        f"{instructions}\n\nReply with ONE JSON object only, no prose, that validates against this JSON Schema:\n"
        f"{json.dumps(schema.model_json_schema(), separators=(',', ':'))}"
    )
    last_error = "no model tried"
    tried: list[str] = []
    all_unknown = True
    models = list(settings.groq_model_chain)
    index = 0
    while index < len(models):
        model = models[index]
        index += 1
        tried.append(model)
        try:
            text = _chat(model, system, user, temperature)
            return schema.model_validate_json(text), model
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            last_error = f"{model}: {_error_detail(exc)}"
            if status in (401, 403):
                raise GroqError(f"Groq rejected the API key (HTTP {status}).") from exc
            all_unknown = all_unknown and status == 404
            logger.info("Groq %s failed: %s", model, last_error)
        except (httpx.HTTPError, ValidationError, KeyError, ValueError) as exc:
            all_unknown = False
            last_error = f"{model}: {str(exc)[:200]}"
            logger.info("Groq %s failed: %s", model, last_error)
        if index == len(models) and all_unknown and len(models) == len(settings.groq_model_chain):
            try:
                extra = [m for m in discover_models() if m not in tried][:3]
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                last_error = f"configured models unknown, and listing models failed: {str(exc)[:120]}"
                extra = []
            if extra:
                logger.warning("Configured Groq models %s are unknown; trying %s", tried, extra)
            models.extend(extra)
    raise GroqError(f"Every Groq model failed (tried {', '.join(tried)}). Last error: {last_error}")
