"""Check and normalize what a classifier returned, before anyone relies on it.

AI models can return values in the wrong format, or invent values that are not in the
document. This step:

- keeps only the fields defined for the category, and lists every expected field, so a
  missing value is shown as "not found" instead of silently disappearing;
- normalizes dates (YYYY-MM-DD), amounts (1250.00) and currencies (USD);
- checks that every value is grounded in the document text and records the page it was
  found on. A value that cannot be traced back to the document is flagged as uncertain;
- caps each field's confidence by the classification confidence.
"""

from __future__ import annotations

import re

from docuflow.categories import FieldKind, FieldSpec, get_category
from docuflow.models import Classification, FieldValue
from docuflow.parsing import (
    CURRENCY_SYMBOLS,
    find_dates,
    money_str,
    parse_currency,
    parse_date,
    parse_money,
)

UNCERTAIN_CAP = 0.4
_WS = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS.sub(" ", text).strip().lower()


def _norm_number(text: str) -> str:
    return re.sub(r"[,\s]", "", text)


class PageIndex:
    """Finds which page a piece of text came from."""

    def __init__(self, pages: list[str]) -> None:
        self.pages = [_norm(p) for p in pages]
        self.numeric_pages = [_norm_number(p) for p in self.pages]

    def find(self, snippet: str | None) -> int | None:
        if not snippet or len(snippet.strip()) < 2:
            return None
        needle = _norm(snippet)
        for number, page in enumerate(self.pages, start=1):
            if needle in page:
                return number
        return None

    def find_number(self, amount: str) -> int | None:
        needle = _norm_number(amount)
        for number, page in enumerate(self.numeric_pages, start=1):
            if needle in page:
                return number
        return None


def normalize_value(spec: FieldSpec, raw: str) -> tuple[str | None, str | None]:
    """Returns (normalized value, problem description)."""
    raw = raw.strip()
    if spec.kind is FieldKind.DATE:
        parsed = parse_date(raw)
        return (parsed.isoformat(), None) if parsed else (raw, "Date format not recognized")
    if spec.kind is FieldKind.MONEY:
        amount = parse_money(raw)
        return (money_str(amount), None) if amount is not None else (raw, "Not a valid amount")
    if spec.kind is FieldKind.CURRENCY:
        code = parse_currency(raw)
        return (code, None) if code else (raw, "Unknown currency")
    return " ".join(raw.split())[:200], None


def _grounded_page(spec: FieldSpec, field: FieldValue, index: PageIndex) -> int | None:
    """The page the value can be traced to, or None if it is not in the document."""
    if page := index.find(field.source_text):
        # The quoted source must actually support the value.
        if spec.kind is FieldKind.DATE:
            dates = {d.isoformat() for _, d in find_dates(field.source_text or "")}
            if field.value not in dates:
                return None
        elif spec.kind is FieldKind.MONEY:
            amount = parse_money(field.source_text)
            if amount is None or money_str(amount) != field.value:
                return index.find_number(field.value or "") if field.value else None
        return page
    if not field.value:
        return None
    if spec.kind is FieldKind.MONEY:
        return index.find_number(field.value)
    if spec.kind is FieldKind.CURRENCY:
        return index.find(field.value) or _currency_symbol_page(field.value, index)
    if spec.kind is FieldKind.DATE:
        return None  # a date is only grounded through its source text
    return index.find(field.value)


def _currency_symbol_page(code: str, index: PageIndex) -> int | None:
    for symbol, symbol_code in CURRENCY_SYMBOLS.items():
        if symbol_code == code and (page := index.find(symbol)):
            return page
    return None


def validate(result: Classification, pages: list[str]) -> Classification:
    category = get_category(result.category)
    index = PageIndex(pages)
    checked: dict[str, FieldValue] = {}

    for spec in category.fields:
        incoming = result.fields.get(spec.key)
        if incoming is None or not (incoming.value or "").strip():
            checked[spec.key] = FieldValue(key=spec.key, found=False, note="Not found")
            continue

        value, problem = normalize_value(spec, incoming.value or "")
        field = FieldValue(
            key=spec.key,
            value=value,
            found=True,
            source_text=(incoming.source_text or "").strip()[:300] or None,
            uncertain=incoming.uncertain,
            note=incoming.note,
        )
        field.page = _grounded_page(spec, field, index)
        if problem:
            field.uncertain, field.note = True, problem
        elif field.page is None:
            field.uncertain, field.note = True, "Could not find this value in the document text"
        elif field.uncertain and not field.note:
            field.note = "The AI was unsure about this value"

        confidence = min(incoming.confidence or result.confidence, result.confidence)
        field.confidence = round(
            min(confidence, UNCERTAIN_CAP) if field.uncertain else confidence, 2
        )
        checked[spec.key] = field

    return Classification(
        category=category.key,
        confidence=result.confidence,
        fields=checked,
        provider=result.provider,
    )


def needs_attention(result: Classification) -> bool:
    """True if any extracted value is flagged as uncertain."""
    return any(f.uncertain for f in result.fields.values())
