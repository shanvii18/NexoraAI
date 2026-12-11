"""
Gemini-powered product extraction service.

Converts a supplier catalogue row plus deterministic column mappings into a
validated NEXORA Product using structured JSON output from the Gemini API.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from pydantic import ValidationError

from app.core.config import settings
from app.models.mapping import ColumnMappingResult, MappingType
from app.models.product import Product

logger = logging.getLogger(__name__)

EXTRACTION_INSTRUCTIONS = """
You are NEXORA's industrial product data extraction engine.

Convert messy supplier product information into the provided normalized Product schema.

Rules:
- Never invent facts.
- If information is missing, return null or empty lists according to the schema.
- Preserve source evidence when possible in attribute raw_value fields.
- Technical attributes must use the ProductAttribute structure in the attributes list.
- Include confidence between 0 and 1 for extracted attributes.
- Use AttributeStatus EXTRACTED when the value comes directly from source data.
- Use AttributeStatus INFERRED only when clearly supported by source context.
- Do not guess ambiguous values.
- Preserve manufacturer part numbers exactly as provided in the source row.
- Normalize obvious formatting differences but do not alter factual values.
- Use ValidationStatus on quality.validation_status when appropriate.
- Put source text in attribute raw_value when available; reference source columns in evidence_ids.
- Return JSON only.
- The response must validate against the Product schema.
""".strip()

# Maps flat target_field names from column mapping to nested Product locations.
TARGET_FIELD_PATHS: dict[str, tuple[str, ...]] = {
    "manufacturer_name": ("identity", "manufacturer_name"),
    "brand_name": ("identity", "brand_name"),
    "manufacturer_part_number": ("identity", "manufacturer_part_number"),
    "product_name": ("identity", "product_name"),
    "trade_name": ("identity", "trade_name"),
    "mobile_description": ("descriptions", "mobile_description"),
    "invoice_description": ("descriptions", "invoice_description"),
    "short_description": ("descriptions", "short_description"),
    "long_description": ("descriptions", "long_description"),
    "retail_description": ("descriptions", "retail_description"),
    "marketing_description": ("descriptions", "marketing_description"),
    "upc": ("identifiers", "upc"),
    "ean": ("identifiers", "ean"),
    "gtin": ("identifiers", "gtin"),
    "part_number": ("identifiers", "part_number"),
    "department": ("classification", "department"),
    "class": ("classification", "class"),
    "fine": ("classification", "fine"),
    "classpath": ("classification", "classpath"),
    "unspsc": ("classification", "unspsc"),
}

_client: Any | None = None
_genai_types: Any | None = None


class ExtractionError(Exception):
    """Raised when Gemini extraction or Product validation fails."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def get_gemini_client() -> Any:
    """
    Return a shared Gemini client configured from environment settings.

    The API key is validated BEFORE any Google SDK import so that a missing
    key produces a clean 503 rather than an unhandled import error.
    """
    global _client

    if not settings.gemini_api_key:
        raise ExtractionError(
            "GEMINI_API_KEY is not configured. Set it in your environment or .env file.",
            status_code=503,
        )

    if _client is None:
        try:
            from google import genai
        except Exception as exc:  # noqa: BLE001
            raise ExtractionError(
                "The Google GenAI SDK could not be imported. "
                "Ensure 'google-genai' is installed in the active environment.",
                status_code=503,
            ) from exc
        from google.genai import types

        # One attempt per HTTP call with a hard timeout: retries and model
        # fallback are handled by call_gemini_for_product, which can switch to
        # another model. Without this the SDK retried a 503 ("high demand")
        # silently for minutes before our fallback ever ran.
        _client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                timeout=settings.gemini_request_timeout_s * 1000,  # milliseconds
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    return _client


def _load_genai_types() -> Any:
    """Lazily import the GenAI `types` module, raising a clear error on failure."""
    global _genai_types

    if _genai_types is None:
        try:
            from google.genai import types
        except Exception as exc:  # noqa: BLE001
            raise ExtractionError(
                "The Google GenAI SDK could not be imported. "
                "Ensure 'google-genai' is installed in the active environment.",
                status_code=503,
            ) from exc
        _genai_types = types

    return _genai_types


_JSON_FENCE_RE = re.compile(r"^```[a-zA-Z]*\n(.*)\n```$", re.DOTALL)


def _extract_json_text(raw: str) -> str:
    """Strip Markdown code fences and stray whitespace from a JSON payload."""
    cleaned = raw.strip()
    match = _JSON_FENCE_RE.match(cleaned)
    if match:
        cleaned = match.group(1).strip()
    return cleaned


# HTTP status codes from the Gemini API and how we react to them.
_AUTH_ERRORS = {401, 403}  # bad / unauthorised key: no point retrying any model
_SKIP_MODEL_ERRORS = {404}  # model retired or unknown: move to the next model now


def _status_code(exc: Exception) -> int | None:
    """Best-effort HTTP status from a google-genai exception."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return code if isinstance(code, int) else None


def call_gemini_for_product(payload: str) -> Product:
    """
    Extract one product: Gemini first, then Groq (if GROQ_API_KEY is set)
    when Gemini is unavailable, out of quota or failing.
    """
    try:
        return _call_gemini_for_product(payload)
    except ExtractionError as gemini_error:
        from app.services.groq import GroqError, groq_available, groq_json

        if not groq_available():
            raise
        logger.warning("Gemini extraction failed (%s); falling back to Groq", gemini_error.message[:120])
        try:
            product, model = groq_json(EXTRACTION_INSTRUCTIONS, f"SOURCE DATA:\n{payload}", Product)
        except GroqError as groq_error:
            raise ExtractionError(
                "The AI providers are busy right now (Gemini and Groq both failed); please retry shortly.",
                status_code=502,
            ) from groq_error
        logger.info("Groq model %s answered (fallback)", model)
        return product


def _call_gemini_for_product(payload: str) -> Product:
    """Call Gemini with structured output constrained to the Product schema.

    Tries each model in ``settings.gemini_model_chain``:
      * 404 (model retired)       -> skip to the next model immediately
      * 401/403 (key rejected)    -> fail fast with a clear message
      * 429 / 5xx / malformed JSON / network errors -> retry with
        exponential backoff, then fall through to the next model

    Never returns a fabricated Product on failure — it raises ExtractionError.
    """
    client = get_gemini_client()
    genai_types = _load_genai_types()
    # With a backup provider configured, fail over fast instead of waiting out retries.
    attempts = 1 if settings.groq_api_key else max(1, settings.gemini_max_retries)
    last_error: Exception | None = None

    for model in settings.gemini_model_chain:
        for attempt in range(attempts):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=f"{EXTRACTION_INSTRUCTIONS}\n\nSOURCE DATA:\n{payload}",
                    config=genai_types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=Product,
                        temperature=0.1,
                    ),
                )
                product = parse_product_response(response)
                logger.debug("Gemini model %s answered", model)  # counted by eval/run_eval.py
                return product
            except Exception as exc:  # noqa: BLE001 — classified below
                last_error = exc
                code = _status_code(exc)
                if code in _AUTH_ERRORS:
                    raise ExtractionError(
                        "Gemini rejected the API key (HTTP %d). Check GEMINI_API_KEY." % code,
                        status_code=503,
                    ) from exc
                if code in _SKIP_MODEL_ERRORS:
                    logger.warning("Gemini model %s unavailable (404); trying next model", model)
                    break
                logger.info(
                    "Gemini %s attempt %d/%d failed: %s", model, attempt + 1, attempts, exc
                )
                if attempt < attempts - 1:
                    time.sleep(min(30.0, settings.gemini_retry_backoff_s * (2**attempt)))

    raise ExtractionError(
        "Gemini extraction failed on every configured model "
        f"({', '.join(settings.gemini_model_chain)}). The service may be busy or rate "
        "limited; please retry shortly.",
        status_code=502,
    ) from last_error


def _cell_value(row: dict[str, Any], source_column: str) -> Any:
    """Return a row cell value, tolerating minor header mismatches."""
    if source_column in row:
        return row[source_column]

    normalized = source_column.strip().lower()
    for key, value in row.items():
        if str(key).strip().lower() == normalized:
            return value
    return None


def _is_present(value: Any) -> bool:
    if value is None:
        return False
    return str(value).strip() != ""


def split_row_by_mappings(
    row: dict[str, Any],
    mappings: list[ColumnMappingResult],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """
    Split supplier row values into deterministic, unmapped technical, and ambiguous fields.
    """
    mapped_fields: dict[str, Any] = {}
    unmapped_technical: dict[str, Any] = {}
    ambiguous_fields: dict[str, Any] = {}

    for mapping in mappings:
        value = _cell_value(row, mapping.source_column)
        if not _is_present(value):
            continue

        if mapping.mapping_type in {MappingType.EXACT, MappingType.ALIAS} and mapping.target_field:
            mapped_fields[mapping.target_field] = value
        elif mapping.mapping_type == MappingType.UNMAPPED:
            unmapped_technical[mapping.source_column] = value
        elif mapping.mapping_type == MappingType.AMBIGUOUS:
            ambiguous_fields[mapping.source_column] = value

    return mapped_fields, unmapped_technical, ambiguous_fields


def build_extraction_payload(
    row: dict[str, Any],
    mappings: list[ColumnMappingResult],
    mapped_fields: dict[str, Any],
    unmapped_technical: dict[str, Any],
    ambiguous_fields: dict[str, Any],
) -> str:
    """Build the JSON payload sent to Gemini."""
    payload = {
        "supplier_row": row,
        "column_mappings": [mapping.model_dump(mode="json") for mapping in mappings],
        "deterministic_mapped_fields": mapped_fields,
        "unmapped_technical_fields": unmapped_technical,
        "ambiguous_fields": ambiguous_fields,
    }
    return json.dumps(payload, indent=2, default=str)


def _set_nested_field(product_data: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    node = product_data
    for key in path[:-1]:
        node = node.setdefault(key, {})
    node[path[-1]] = value


def apply_deterministic_mappings(
    product: Product,
    mapped_fields: dict[str, Any],
) -> Product:
    """Apply deterministic mapped values on top of the Gemini extraction result."""
    product_data = product.model_dump(mode="json", by_alias=True)

    for target_field, value in mapped_fields.items():
        path = TARGET_FIELD_PATHS.get(target_field)
        if path is not None:
            _set_nested_field(product_data, path, value)

    return Product.model_validate(product_data)


def parse_product_response(response: Any) -> Product:
    """Parse and validate a Gemini response into a Product instance."""
    parsed = getattr(response, "parsed", None)
    if parsed is not None:
        if isinstance(parsed, Product):
            return parsed
        return Product.model_validate(parsed)

    response_text = getattr(response, "text", None)
    if response_text:
        try:
            return Product.model_validate(json.loads(_extract_json_text(response_text)))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ExtractionError(
                "Gemini returned malformed product JSON.",
                status_code=502,
            ) from exc

    raise ExtractionError("Gemini returned an empty response.", status_code=502)


def extract_product(row: dict[str, Any], mappings: list[ColumnMappingResult]) -> Product:
    """
    Extract a normalized Product from one supplier row and column mappings.

    Flow:
        1. Split mapped vs unmapped fields
        2. Send source data to Gemini
        3. Validate structured JSON as Product
        4. Apply deterministic mapped fields
    """
    mapped_fields, unmapped_technical, ambiguous_fields = split_row_by_mappings(row, mappings)
    payload = build_extraction_payload(
        row=row,
        mappings=mappings,
        mapped_fields=mapped_fields,
        unmapped_technical=unmapped_technical,
        ambiguous_fields=ambiguous_fields,
    )

    product = call_gemini_for_product(payload)
    return apply_deterministic_mappings(product, mapped_fields)
