"""Async retry decorator with exponential backoff for HTTP operations."""

from __future__ import annotations

import asyncio
import functools
import logging
from collections.abc import Callable
from typing import Any, ParamSpec, TypeVar

import httpx

logger = logging.getLogger("scout.retry")

P = ParamSpec("P")
T = TypeVar("T")

# HTTP status codes that should be retried (server errors)
_RETRYABLE_STATUS_CODES = range(500, 600)


def with_retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
) -> Callable[[Callable[P, Any]], Callable[P, Any]]:
    """Decorator for async functions that retries on transient HTTP errors.

    Uses exponential backoff: base_delay * 2^attempt (e.g., 1s, 2s, 4s).

    Only retries on:
    - httpx.HTTPStatusError with 5xx status codes (not 4xx)
    - httpx.ConnectError
    - httpx.TimeoutException

    Logs each retry attempt at WARNING level. Raises the original exception
    after max_attempts are exhausted.

    Args:
        max_attempts: Maximum number of attempts before raising. Defaults to 3.
        base_delay: Base delay in seconds for backoff. Defaults to 1.0.

    Returns:
        Decorator that wraps an async function with retry logic.
    """

    def decorator(func: Callable[P, Any]) -> Callable[P, Any]:
        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:
            last_exception: Exception | None = None

            for attempt in range(max_attempts):
                try:
                    return await func(*args, **kwargs)
                except httpx.HTTPStatusError as exc:
                    # Only retry 5xx server errors, not 4xx client errors
                    if exc.response.status_code not in _RETRYABLE_STATUS_CODES:
                        raise
                    last_exception = exc
                except (httpx.ConnectError, httpx.TimeoutException) as exc:
                    last_exception = exc

                if attempt < max_attempts - 1:
                    delay = base_delay * (2 ** attempt)
                    logger.warning(
                        "Retry %d/%d for %s after %.1fs: %s",
                        attempt + 1,
                        max_attempts - 1,
                        func.__name__,
                        delay,
                        last_exception,
                    )
                    await asyncio.sleep(delay)

            # All attempts exhausted — raise the last exception
            raise last_exception  # type: ignore[misc]

        return wrapper

    return decorator
