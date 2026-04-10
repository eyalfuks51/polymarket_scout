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
