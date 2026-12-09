"""Turn AI-provider failures into specific, student-readable messages.

Three "AI is used up" cases are kept distinct so the app can say exactly what
happened and when to retry:

- budget_exhausted : BudgetPrep's own daily token cap (GROQ_DAILY_TOKEN_BUDGET)
                     is used up. Resets at midnight, server time (UTC on Render).
- quota_exhausted  : the provider's daily/free quota is used up (Groq tokens or
                     requests per day, or the Gemini embedding quota).
- rate_limited     : too many requests in a short window (per-minute limits).

Anything else from the provider is reported as service_error.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional

AIErrorCode = Literal["budget_exhausted", "quota_exhausted", "rate_limited", "service_error"]
QUOTA_CODES = ("budget_exhausted", "quota_exhausted", "rate_limited")

_SERVICE_NAMES = {"groq": "Groq (the AI that writes answers)", "gemini": "Google Gemini (the search service)"}
_WAIT_RE = re.compile(r"try again in\s+((?:\d+h)?(?:\d+m)?(?:[\d.]+s)?)", re.IGNORECASE)
_DAILY_RE = re.compile(r"per day|\bTPD\b|\bRPD\b|daily", re.IGNORECASE)
_MINUTE_RE = re.compile(r"per minute|\bTPM\b|\bRPM\b", re.IGNORECASE)


class AIServiceError(Exception):
    """Raised when an AI feature cannot run because of a quota, rate limit or provider error."""

    def __init__(self, code: AIErrorCode, message: str, retry_after_seconds: Optional[int] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after_seconds = retry_after_seconds

    @property
    def http_status(self) -> int:
        return 429 if self.code in QUOTA_CODES else 503

    def to_detail(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "retry_after_seconds": self.retry_after_seconds}


@dataclass
class _Wait:
    seconds: int

    def human(self) -> str:
        s = max(1, int(self.seconds))
        if s < 90:
            return f"{s} seconds"
        m = math.ceil(s / 60)
        if m < 90:
            return f"{m} minutes"
        h, m = divmod(m, 60)
        return f"{h} h {m} min" if m else f"{h} hours"


def seconds_until_utc_midnight(now: Optional[datetime] = None) -> int:
    now = now or datetime.now(timezone.utc)
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((tomorrow - now).total_seconds())


def budget_exhausted_error(now: Optional[datetime] = None) -> AIServiceError:
    wait = seconds_until_utc_midnight(now)
    return AIServiceError(
        "budget_exhausted",
        "BudgetPrep's daily AI limit has been used up, so new summaries, quiz questions and answers "
        f"can't be generated right now. It resets at midnight UTC, in about {_Wait(wait).human()}. "
        "Source paragraphs can still be opened.",
        wait,
    )


_RETRY_DELAY_RE = re.compile(r"retryDelay['\"]?\s*:\s*['\"]?(\d+)(?:\.\d+)?s", re.IGNORECASE)


def _parse_wait_seconds(text: str) -> Optional[int]:
    d = _RETRY_DELAY_RE.search(text or "")  # Gemini: "retryDelay": "33s"
    if d:
        return int(d.group(1)) or None
    m = _WAIT_RE.search(text or "")
    if not m or not m.group(1):
        return None
    total = 0.0
    for value, unit in re.findall(r"([\d.]+)([hms])", m.group(1)):
        total += float(value) * {"h": 3600, "m": 60, "s": 1}[unit]
    return math.ceil(total) or None


def _status_code(exc: Exception) -> Optional[int]:
    for attr in ("status_code", "code", "status"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    resp = getattr(exc, "response", None)
    val = getattr(resp, "status_code", None)
    return val if isinstance(val, int) else None


def _retry_after_header(exc: Exception) -> Optional[int]:
    headers = getattr(getattr(exc, "response", None), "headers", None)
    if not headers:
        return None
    try:
        raw = headers.get("retry-after")
        return int(float(raw)) if raw is not None else None
    except (TypeError, ValueError):
        return None


def classify_exception(exc: Exception, service: Literal["groq", "gemini"] = "groq") -> Optional[AIServiceError]:
    """Map a provider exception to an AIServiceError, or None if it is not an AI-provider error."""
    if isinstance(exc, AIServiceError):
        return exc
    text = str(exc)
    status = _status_code(exc)
    is_429 = status == 429 or "429" in text or "rate limit" in text.lower() or "RESOURCE_EXHAUSTED" in text
    name = _SERVICE_NAMES[service]
    if is_429:
        wait = _parse_wait_seconds(text) or _retry_after_header(exc)
        daily = bool(_DAILY_RE.search(text)) or ("quota" in text.lower() and not _MINUTE_RE.search(text))
        if daily:
            hint = f"in about {_Wait(wait).human()}" if wait else "later today or tomorrow"
            return AIServiceError(
                "quota_exhausted",
                f"The free daily quota of {name} is used up, so this can't be generated right now. "
                f"Please try again {hint}.",
                wait,
            )
        wait = wait or 60
        return AIServiceError(
            "rate_limited",
            f"Too many AI requests in the last minute ({name} rate limit). "
            f"Please wait about {_Wait(wait).human()} and try again.",
            wait,
        )
    if service == "gemini" and status is None and "genai" not in type(exc).__module__:
        # Unknown non-provider error (e.g. a Supabase failure): let the caller handle it.
        return None
    if status is not None and status >= 500 or "timeout" in text.lower() or "connection" in text.lower():
        return AIServiceError(
            "service_error",
            f"{name} is not responding right now. Please try again in a minute.",
            60,
        )
    return None
