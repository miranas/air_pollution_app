"""
Shared HTTP client for ARSO XML feeds.

Both the air-quality feed and the meteorological feed use the same retry
policy: transient failures are retried, permanent ones are not.
"""
import logging
import time
from typing import Optional, Tuple

import requests

MAX_ATTEMPTS = 3                              # 1 attempt + 2 retries
BACKOFF_SECONDS = (1.0, 2.0)                  # sleep before retry 1, retry 2
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
CONNECT_TIMEOUT = 3.05                        # fail fast if ARSO is unreachable


def is_retryable(exc: requests.RequestException) -> bool:
    """Return True when retrying the same request can plausibly succeed.

    Timeout and ConnectionError are transient by nature. HTTPError carries the
    response, so retry only rate limiting (429) and server-side failures (5xx);
    other 4xx errors will not fix themselves.
    """
    if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return True
    response = getattr(exc, "response", None)
    return response is not None and response.status_code in RETRYABLE_STATUS_CODES


def fetch_xml(
    url: str,
    *,
    read_timeout: float,
    label: str,
    max_attempts: int = MAX_ATTEMPTS,
    backoff: Tuple[float, ...] = BACKOFF_SECONDS,
) -> Tuple[bool, Optional[str], Optional[str]]:
    """Fetch an XML document with retries on transient failures.

    Returns:
        (True, xml_text, None) on success.
        (False, None, error_message) after the last attempt fails.
    """
    last_error = "unknown error"
    attempt = 0

    for attempt in range(1, max_attempts + 1):
        try:
            logging.info(
                "Fetching %s xml data (attempt %d/%d)", label, attempt, max_attempts
            )
            response = requests.get(
                url,
                timeout=(CONNECT_TIMEOUT, read_timeout),  # (connect, read)
            )
            response.encoding = "utf-8"
            response.raise_for_status()
            xml_text = response.text
            logging.info(
                "Successfully fetched %s xml data length: %d characters",
                label,
                len(xml_text),
            )
            return True, xml_text, None

        except requests.RequestException as exc:
            last_error = f"{type(exc).__name__}: {exc}"

            if attempt >= max_attempts or not is_retryable(exc):
                break

            delay = backoff[attempt - 1]
            logging.warning(
                "%s fetch failed (attempt %d/%d): %s; retrying in %.1fs",
                label, attempt, max_attempts, exc, delay,
            )
            time.sleep(delay)

    logging.error(
        "%s fetch failed after %d attempt(s): %s", label, attempt, last_error
    )
    return (
        False,
        None,
        f"{label} fetch failed after {attempt} attempt(s): {last_error}",
    )
