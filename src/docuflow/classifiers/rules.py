"""Rules mode: free, fast, offline keyword and pattern matching.

Used on its own, or as the fallback when no AI model is available. The keywords and the
field labels it looks for come from the category registry.
"""

from __future__ import annotations

import re
from functools import lru_cache

from docuflow.categories import CATEGORIES, OTHER, Category, FieldKind, FieldSpec, get_category
from docuflow.models import Classification, FieldValue
from docuflow.parsing import find_dates, parse_currency, parse_date, parse_money

MIN_SCORE = 2.5
GUESS_CONFIDENCE = 0.6  # for values found by a heuristic rather than a clear label
# Party fields that can fall back to "the company name at the top of the page".
HEADER_PARTY_FIELDS = {"vendor_name", "merchant_name", "bank_name"}

_COMPILED = {c.key: [(re.compile(p, re.IGNORECASE), w) for p, w in c.keywords] for c in CATEGORIES}


@lru_cache(maxsize=256)
def _label_pattern(hint: str) -> re.Pattern[str]:
    """Matches 'Hint: value' at the start of a line or after a wide gap / column bar."""
    words = r"\s+".join(re.escape(w) for w in hint.split())
    return re.compile(
        rf"(?:^|(?<=\s\s)|(?<=\|))[ \t]*{words}\b[ \t]*(?:[:#.\-]|no\.?)?[ \t]*(?P<value>[^\n]*)$",
        re.IGNORECASE | re.MULTILINE,
    )


def _labelled(text: str, hints: tuple[str, ...]) -> tuple[str, str] | None:
    """Returns (value, source line) for the first hint that has a value."""
    for hint in hints:
        for match in _label_pattern(hint).finditer(text):
            value = match.group("value").strip()
            if value:
                line = _line_at(text, match.start("value"))
                return value, line
    return None


def _line_at(text: str, index: int) -> str:
    start = text.rfind("\n", 0, index) + 1
    end = text.find("\n", index)
    return text[start : end if end != -1 else len(text)].strip()


def _first_field(value: str) -> str:
    """Cut a value at a wide gap, so 'ACME   Date: 2026' gives 'ACME'."""
    return re.split(r"\s{3,}|\t|\|", value, maxsplit=1)[0].strip(" :-")


_SKIP_HEADER = re.compile(
    r"invoice|receipt|statement|purchase order|expense|page \d|^\W*$|tel|phone|www\.|@",
    re.IGNORECASE,
)


def _header_party(text: str, must_contain: str | None = None) -> str | None:
    for line in text.splitlines()[:8]:
        clean = line.strip()
        if not (2 < len(clean) <= 60) or re.search(r"\d{3,}", clean) or _SKIP_HEADER.search(clean):
            continue
        if must_contain and must_contain not in clean.lower():
            continue
        return clean
    return None


def _value(key: str, value: str | None, source: str | None, *, guess: bool = False) -> FieldValue:
    return FieldValue(
        key=key,
        value=value,
        found=value is not None,
        source_text=source,
        confidence=GUESS_CONFIDENCE if guess else 0.9,
        note="Guessed from the document layout" if guess else None,
    )


def _extract_field(spec: FieldSpec, category: Category, text: str) -> FieldValue | None:
    if spec.key in {"period_start", "period_end"}:
        return _statement_period(spec.key, text)

    hit = _labelled(text, spec.hints) if spec.hints else None

    if spec.kind is FieldKind.DATE:
        if hit and (parsed := parse_date(hit[0])):
            return _value(spec.key, parsed.isoformat(), hit[1])
        if spec.key == category.date_field and (dates := find_dates(text)):
            position, first = dates[0]
            return _value(spec.key, first.isoformat(), _line_at(text, position), guess=True)
        return None

    if spec.kind is FieldKind.MONEY:
        if hit and (amount := parse_money(hit[0])) is not None:
            return _value(spec.key, f"{amount:.2f}", hit[1])
        return None

    if spec.kind is FieldKind.CURRENCY:
        return _currency(category, text)

    if hit and (value := _first_field(hit[0])):
        return _value(spec.key, value[:120], hit[1])
    if spec.key in HEADER_PARTY_FIELDS:
        must = "bank" if spec.key == "bank_name" else None
        if party := _header_party(text, must):
            return _value(spec.key, party, party, guess=True)
    if spec.key == "title":
        if title := next((ln.strip() for ln in text.splitlines() if ln.strip()), None):
            return _value(spec.key, title[:120], title, guess=True)
    return None


def _currency(category: Category, text: str) -> FieldValue | None:
    # Prefer the currency written next to the main amount.
    for spec in category.fields:
        if spec.kind is FieldKind.MONEY and (hit := _labelled(text, spec.hints)):
            if code := parse_currency(hit[1]):
                return _value("currency", code, hit[1])
    if code := parse_currency(text):
        return _value("currency", code, None, guess=True)
    return None


_PAGE_MARKER = re.compile(r"^\[Page \d+\]\n", re.MULTILINE)
_PERIOD_LINE = re.compile(r"^.*\b(statement\s+period|period)\b.*$", re.IGNORECASE | re.MULTILINE)


def _statement_period(key: str, text: str) -> FieldValue | None:
    match = _PERIOD_LINE.search(text)
    if not match:
        return None
    line = match.group(0).strip()
    dates = [d for _, d in find_dates(line)]
    if not dates:
        return None
    chosen = dates[0] if key == "period_start" else dates[-1]
    if key == "period_start" and len(dates) < 2:
        return None
    return _value(key, chosen.isoformat(), line)


class RulesClassifier:
    name = "rules"

    def score(self, text: str) -> dict[str, float]:
        return {
            key: sum(weight for rx, weight in patterns if rx.search(text))
            for key, patterns in _COMPILED.items()
            if patterns
        }

    def classify(self, text: str) -> Classification:
        text = _PAGE_MARKER.sub("", text)  # the page markers added for AI models
        ranked = sorted(self.score(text).items(), key=lambda kv: kv[1], reverse=True)
        (top_key, top), (_, second) = ranked[0], ranked[1]

        if top < MIN_SCORE:
            category, confidence = get_category(OTHER), 0.3
        else:
            category = get_category(top_key)
            strength = min(top / 8.0, 1.0)  # how much evidence
            margin = (top - second) / top  # how clearly it beats the runner-up
            confidence = round(min(0.95, 0.35 + 0.35 * strength + 0.3 * margin), 2)

        fields: dict[str, FieldValue] = {}
        for spec in category.fields:
            if (found := _extract_field(spec, category, text)) is not None:
                fields[spec.key] = found
        return Classification(
            category=category.key, confidence=confidence, fields=fields, provider=self.name
        )
