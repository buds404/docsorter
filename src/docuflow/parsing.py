"""Parse dates, amounts and currencies the way they appear in real documents."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

MONTHS = {
    m: i + 1
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    )
}

_ISO_DATE = re.compile(r"\b((?:19|20)\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b")
_NUM_DATE = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-]((?:19|20)\d{2})\b")
_TEXT_DATE_MDY = re.compile(
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?"
    r"\s+((?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_TEXT_DATE_DMY = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?"
    r"\s+((?:19|20)\d{2})\b",
    re.IGNORECASE,
)

CURRENCY_SYMBOLS = {"₱": "PHP", "€": "EUR", "£": "GBP", "¥": "JPY", "₹": "INR", "$": "USD"}
KNOWN_CURRENCIES = {
    "USD", "EUR", "GBP", "JPY", "PHP", "INR", "CAD", "AUD", "SGD", "CHF", "NZD", "HKD",
    "CNY", "MYR", "IDR", "THB", "VND", "KRW", "AED", "SAR", "ZAR", "MXN", "BRL", "SEK",
}  # fmt: skip
_CURRENCY_CODE = re.compile(r"\b(" + "|".join(sorted(KNOWN_CURRENCIES)) + r")\b")
_PESO_PREFIX = re.compile(r"(?<![A-Za-z])(?:Php|P)\s?\d")
_AMOUNT = re.compile(r"-?\(?\d{1,3}(?:[,\s]\d{3})+(?:\.\d{1,2})?\)?|-?\(?\d+(?:\.\d{1,2})?\)?")


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def find_dates(text: str) -> list[tuple[int, date]]:
    """All recognizable dates in the text as (position, date), in reading order."""
    found: list[tuple[int, date]] = []
    for m in _ISO_DATE.finditer(text):
        if d := _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3))):
            found.append((m.start(), d))
    for m in _TEXT_DATE_MDY.finditer(text):
        if d := _safe_date(int(m.group(3)), MONTHS[m.group(1).lower()[:3]], int(m.group(2))):
            found.append((m.start(), d))
    for m in _TEXT_DATE_DMY.finditer(text):
        if d := _safe_date(int(m.group(3)), MONTHS[m.group(2).lower()[:3]], int(m.group(1))):
            found.append((m.start(), d))
    for m in _NUM_DATE.finditer(text):
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        # Ambiguous numeric dates: prefer month/day (US style), fall back to day/month.
        if d := _safe_date(y, a, b) or _safe_date(y, b, a):
            found.append((m.start(), d))
    found.sort(key=lambda item: item[0])
    return found


def parse_date(value: str | None) -> date | None:
    """Parse a single date written in any common format."""
    if not value:
        return None
    dates = find_dates(value.strip())
    return dates[0][1] if dates else None


def parse_money(value: str | None) -> Decimal | None:
    """'$1,250.00' -> Decimal('1250.00'). Returns None if there is no clear number."""
    if not value:
        return None
    match = _AMOUNT.search(value.replace(" ", " "))
    if not match:
        return None
    raw = match.group(0)
    negative = raw.startswith("-") or (raw.startswith("(") and raw.endswith(")"))
    digits = re.sub(r"[^\d.]", "", raw)
    try:
        amount = Decimal(digits).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    return -amount if negative else amount


def parse_currency(value: str | None) -> str | None:
    """Find an ISO currency code, or map a currency symbol to one."""
    if not value:
        return None
    upper = value.upper()
    if code := _CURRENCY_CODE.search(upper):
        return code.group(1)
    if upper.strip() in {"PESO", "PESOS", "PHP", "P"}:
        return "PHP"
    if _PESO_PREFIX.search(value):  # "P 434.50" is how pesos are often printed
        return "PHP"
    for symbol, code in CURRENCY_SYMBOLS.items():
        if symbol in value:
            return code
    return None


def money_str(amount: Decimal) -> str:
    return f"{amount:.2f}"
