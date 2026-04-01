from __future__ import annotations

from typing import Any, Callable

import json
import random
import time
import urllib.error
import urllib.request


OFFICIAL_BASE_API_URL = "https://eiketsu-taisen.net/datalist/api/base"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)
RETRYABLE_HTTP_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
DEFAULT_FETCH_ATTEMPTS = 3
DEFAULT_BACKOFF_SECONDS = 1.0
DEFAULT_BACKOFF_JITTER_SECONDS = 0.25


def fetch_official_base_payload(
    timeout: int = 30,
    *,
    stats: dict[str, int] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[str, dict[str, Any]]:
    if stats is not None:
        stats["attempt_count"] = 0
        stats["retry_count"] = 0

    last_error: Exception | None = None
    for attempt in range(1, DEFAULT_FETCH_ATTEMPTS + 1):
        if stats is not None:
            stats["attempt_count"] = attempt

        try:
            request = urllib.request.Request(
                OFFICIAL_BASE_API_URL,
                headers={"User-Agent": DEFAULT_USER_AGENT},
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body_text = response.read().decode("utf-8")
            return body_text, json.loads(body_text)
        except Exception as exc:
            last_error = exc
            if attempt >= DEFAULT_FETCH_ATTEMPTS or not _is_retryable_official_error(exc):
                raise

            if stats is not None:
                stats["retry_count"] += 1
            sleep_fn(_build_retry_delay(attempt))

    assert last_error is not None
    raise last_error


def _is_retryable_official_error(error: Exception) -> bool:
    if isinstance(error, urllib.error.HTTPError):
        return error.code in RETRYABLE_HTTP_STATUSES
    return isinstance(error, (TimeoutError, ConnectionError, urllib.error.URLError))


def _build_retry_delay(attempt: int) -> float:
    base_delay = DEFAULT_BACKOFF_SECONDS * (2 ** max(0, attempt - 1))
    jitter = random.uniform(0.0, DEFAULT_BACKOFF_JITTER_SECONDS)
    return base_delay + jitter
