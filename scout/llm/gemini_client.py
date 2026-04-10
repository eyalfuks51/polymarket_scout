"""Gemini API client for non-critical LLM paths (news monitoring, classification).

Exposes call_gemini_json() — a synchronous function returning GeminiResult.
Designed to be called from asyncio.to_thread() by async callers.

IMPORTANT: Does NOT raise exceptions on failure. Returns GeminiResult(success=False).
Critical paths (context_engine, debate) remain on Claude CLI subprocess.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field

import google.genai as genai
import google.genai.types as genai_types

logger = logging.getLogger("scout.llm.gemini")

_DEFAULT_MODEL = "gemini-2.5-flash-lite"


@dataclass
class GeminiResult:
    text: str = ""
    parsed_json: dict | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    success: bool = False
    error: str | None = None


def call_gemini_json(
    prompt: str,
    model: str = _DEFAULT_MODEL,
    timeout_s: int = 60,
    use_grounding: bool = False,
) -> GeminiResult:
    """Call Gemini and enforce JSON output via response_mime_type.

    Args:
        prompt: Full prompt string (system + user combined, or user only).
        model: Gemini model name. Default: gemini-2.5-flash-lite.
        timeout_s: Request timeout in seconds. (Note: google-genai SDK
                   does not support per-request timeout directly; this is
                   reserved for future use / documentation.)
        use_grounding: If True, log a warning — grounding not available on
                       free tier and will be silently ignored.

    Returns:
        GeminiResult. Never raises exceptions — failures return success=False.
    """
    from scout.config import get_settings

    settings = get_settings()
    api_key = settings.gemini_api_key

    if not api_key:
        return GeminiResult(success=False, error="GEMINI_API_KEY not set")

    if use_grounding:
        logger.warning(
            "use_grounding=True requested but not supported on free tier — ignoring"
        )

    client = genai.Client(api_key=api_key)
    generation_config = genai_types.GenerateContentConfig(
        response_mime_type="application/json",
    )

    max_attempts = 2
    last_exc: Exception | None = None
    start = time.monotonic()

    for attempt in range(max_attempts):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=generation_config,
            )

            elapsed = time.monotonic() - start

            # Extract token counts from usage metadata
            input_tokens = 0
            output_tokens = 0
            if response.usage_metadata is not None:
                input_tokens = getattr(response.usage_metadata, "prompt_token_count", 0) or 0
                output_tokens = (
                    getattr(response.usage_metadata, "candidates_token_count", 0) or 0
                )

            raw_text = response.text or ""

            # Parse JSON — success even if parse fails (text still available)
            parsed_json: dict | None = None
            try:
                parsed_json = json.loads(raw_text)
            except (json.JSONDecodeError, ValueError):
                logger.warning(
                    "gemini call model=%s — response text is not valid JSON (len=%d)",
                    model,
                    len(raw_text),
                )

            result = GeminiResult(
                text=raw_text,
                parsed_json=parsed_json,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                success=True,
            )
            logger.info(
                "gemini call model=%s tokens_in=%d tokens_out=%d duration=%.2fs success=%s",
                model,
                result.input_tokens,
                result.output_tokens,
                elapsed,
                result.success,
            )
            return result

        except Exception as exc:
            last_exc = exc
            exc_str = str(exc)
            is_retryable = (
                "429" in exc_str
                or "503" in exc_str
                or "network" in exc_str.lower()
                or isinstance(exc, (ConnectionError, TimeoutError))
            )
            if not is_retryable:
                break

            # Backoff before retry: 1s after attempt 0, 2s after attempt 1
            sleep_s = attempt + 1
            logger.warning(
                "gemini call model=%s attempt=%d failed (%s) — retrying in %ds",
                model,
                attempt + 1,
                exc_str[:120],
                sleep_s,
            )
            time.sleep(sleep_s)

    elapsed = time.monotonic() - start
    err_msg = str(last_exc) if last_exc else "Unknown error"
    result = GeminiResult(success=False, error=err_msg)
    logger.info(
        "gemini call model=%s tokens_in=%d tokens_out=%d duration=%.2fs success=%s",
        model,
        result.input_tokens,
        result.output_tokens,
        elapsed,
        result.success,
    )
    return result


_DEFAULT_GROUNDED_MODEL = "gemini-2.5-flash"


@dataclass
class GeminiGroundedResult:
    text: str = ""
    parsed_json: dict | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    grounding_sources: list = field(default_factory=list)  # list[str] URIs
    success: bool = False
    error: str | None = None


def call_gemini_grounded_json(
    prompt: str,
    model: str = _DEFAULT_GROUNDED_MODEL,
    timeout_s: int = 120,
) -> GeminiGroundedResult:
    """Call Gemini with Google Search grounding and enforce JSON output.

    Performs web search via google_search tool, returns structured JSON and
    grounding sources. Never raises exceptions — failures return success=False.

    Args:
        prompt: Full prompt string requesting JSON output.
        model: Gemini model name. Default: gemini-2.5-flash (grounding-capable).
        timeout_s: Reserved for future use; SDK does not support per-request timeout.

    Returns:
        GeminiGroundedResult. Never raises exceptions — failures return success=False.
    """
    from scout.config import get_settings

    settings = get_settings()
    api_key = settings.gemini_api_key

    if not api_key:
        return GeminiGroundedResult(success=False, error="GEMINI_API_KEY not set")

    client = genai.Client(api_key=api_key)
    # Note: response_mime_type="application/json" is incompatible with google_search tool.
    # The caller must instruct the model to return JSON via the prompt.
    # Structured JSON is extracted via json.loads() + regex fallback.
    generation_config = genai_types.GenerateContentConfig(
        tools=[genai_types.Tool(google_search=genai_types.GoogleSearch())],
    )

    max_attempts = 2
    last_exc: Exception | None = None
    start = time.monotonic()

    for attempt in range(max_attempts):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=generation_config,
            )

            elapsed = time.monotonic() - start

            # Extract token counts from usage metadata
            input_tokens = getattr(response.usage_metadata, "prompt_token_count", 0) or 0
            output_tokens = (
                getattr(response.usage_metadata, "candidates_token_count", 0) or 0
            )

            raw_text = response.text or ""

            # Extract grounding sources from grounding_metadata
            grounding_sources: list[str] = []
            try:
                chunks = response.candidates[0].grounding_metadata.grounding_chunks
                for chunk in chunks:
                    uri = chunk.web.uri
                    if uri:
                        grounding_sources.append(uri)
            except (AttributeError, IndexError, TypeError):
                grounding_sources = []

            # Parse JSON with regex fallback
            parsed_json: dict | None = None
            try:
                parsed_json = json.loads(raw_text)
            except (json.JSONDecodeError, ValueError):
                # Attempt regex fallback: extract first {...} block
                start_idx = raw_text.find("{")
                end_idx = raw_text.rfind("}")
                if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                    try:
                        parsed_json = json.loads(raw_text[start_idx : end_idx + 1])
                    except (json.JSONDecodeError, ValueError):
                        parsed_json = None
                if parsed_json is None:
                    logger.warning(
                        "gemini grounded call model=%s — response text is not valid JSON (len=%d)",
                        model,
                        len(raw_text),
                    )

            result = GeminiGroundedResult(
                text=raw_text,
                parsed_json=parsed_json,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                grounding_sources=grounding_sources,
                success=True,
            )
            logger.info(
                "gemini grounded call model=%s tokens_in=%d tokens_out=%d duration=%.2fs grounding_sources=%d success=%s",
                model,
                result.input_tokens,
                result.output_tokens,
                elapsed,
                len(grounding_sources),
                result.success,
            )
            return result

        except Exception as exc:
            last_exc = exc
            exc_str = str(exc)
            is_retryable = (
                "429" in exc_str
                or "503" in exc_str
                or "network" in exc_str.lower()
                or isinstance(exc, (ConnectionError, TimeoutError))
            )
            if not is_retryable:
                break

            # Backoff before retry: 1s after attempt 0, 2s after attempt 1
            sleep_s = attempt + 1
            logger.warning(
                "gemini grounded call model=%s attempt=%d failed (%s) — retrying in %ds",
                model,
                attempt + 1,
                exc_str[:120],
                sleep_s,
            )
            time.sleep(sleep_s)

    elapsed = time.monotonic() - start
    err_msg = str(last_exc) if last_exc else "Unknown error"
    result = GeminiGroundedResult(success=False, error=err_msg)
    logger.info(
        "gemini grounded call model=%s tokens_in=%d tokens_out=%d duration=%.2fs grounding_sources=%d success=%s",
        model,
        result.input_tokens,
        result.output_tokens,
        elapsed,
        0,
        result.success,
    )
    return result
