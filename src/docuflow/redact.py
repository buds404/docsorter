"""Mask personal data (PII) in text before it is stored or sent to an AI model.

This is a best-effort, pattern-based filter. It is not a guarantee, and it is designed
to over-mask rather than under-mask.
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?\b")
_PHONE = re.compile(r"(?<!\w)\+?\d[\d ()\-]{8,}\d(?!\w)")
# Long runs of digits (card, account and ID numbers), optionally split by spaces or dashes.
_LONG_NUMBER = re.compile(r"\b(?:\d[ -]?){8,}\d\b")
# Passport / ID style codes such as X1234567 or AB1234567.
_ID_CODE = re.compile(r"\b[A-Z]{1,2}\d{6,9}\b")
_DATE_LIKE = re.compile(r"^\d{4}-\d{2}-\d{2}$|^\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}$")


def _keep_last4(match: re.Match[str]) -> str:
    raw = match.group(0)
    if _DATE_LIKE.match(raw.strip()):
        return raw
    digits = re.sub(r"\D", "", raw)
    return f"[REDACTED-{digits[-4:]}]" if len(digits) >= 4 else "[REDACTED]"


def redact(text: str) -> str:
    text = _EMAIL.sub("[EMAIL]", text)
    text = _SSN.sub("[REDACTED-SSN]", text)
    text = _IBAN.sub(_keep_last4, text)
    text = _LONG_NUMBER.sub(_keep_last4, text)
    text = _PHONE.sub(_keep_last4, text)
    text = _ID_CODE.sub("[REDACTED-ID]", text)
    return text


def mask_value(value: str | None) -> str | None:
    """Mask a single field value, keeping only its last 4 characters."""
    if not value:
        return value
    return "****" + value[-4:] if len(value) > 4 else "****"
