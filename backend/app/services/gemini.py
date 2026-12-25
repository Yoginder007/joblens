"""
Small client for Google's Gemini API, used to read résumés and to make vectors.

Plain HTTP instead of Google's library keeps the server small. The key travels in a
header, never in the address, so it can't end up in a log.
"""
import logging
import re
import time

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

BASE = "https://generativelanguage.googleapis.com/v1beta"
_TRY_AGAIN = {429, 500, 502, 503, 504}


def gemini_post(path: str, payload: dict) -> dict:
    """A single request (tests replace this function)."""
    resp = httpx.post(
        f"{BASE}/{path}", json=payload, headers={"x-goog-api-key": get_settings().GOOGLE_API_KEY}, timeout=60.0,
    )
    resp.raise_for_status()
    return resp.json()


def gemini_call(path: str, payload: dict, patience_s: float = 45) -> dict:
    """Ask Gemini, and try again when it is busy.

    Someone may be waiting for their résumé, so it gives up after ``patience_s``, or at
    once when the wait would be longer than that. The caller decides what happens then.
    """
    delay = 2.0
    give_up_at = time.monotonic() + patience_s
    while True:
        try:
            return gemini_post(path, payload)
        except httpx.HTTPError as exc:
            response = exc.response if isinstance(exc, httpx.HTTPStatusError) else None
            if response is not None and (response.status_code not in _TRY_AGAIN or "PerDay" in response.text):
                raise  # our mistake, or today's free amount is used up
            wait = _asked_to_wait(response) or delay
            if time.monotonic() + wait > give_up_at:
                raise
            problem = type(exc).__name__ if response is None else response.status_code
            logger.warning("Gemini: %s, trying again in %.0f s", problem, wait)
        time.sleep(wait)
        delay *= 3


def _asked_to_wait(response: httpx.Response | None) -> float | None:
    """How long Google asks us to wait: in a header, or as "retryDelay": "27s" in the text."""
    if response is None:
        return None
    asked = re.fullmatch(r"(\d+)", response.headers.get("retry-after", "")) or re.search(
        r'"retryDelay":\s*"([\d.]+)s"', response.text
    )
    return float(asked[1]) if asked else None
