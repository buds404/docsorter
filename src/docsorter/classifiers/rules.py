"""Rules mode: free, fast, offline keyword and pattern matching.

Used on its own, or as the fallback when the AI model is not available.
"""

from __future__ import annotations

import re
from datetime import date

from docsorter.models import Classification, DocType, ExtractedFields

# (pattern, weight). Patterns are matched case-insensitively.
KEYWORDS: dict[DocType, list[tuple[str, float]]] = {
    DocType.INVOICE: [
        (r"\binvoice\b", 3.0),
        (r"\binvoice\s*(no|number|#)", 3.0),
        (r"\bbill\s+to\b", 2.0),
        (r"\bdue\s+date\b", 1.5),
        (r"\bpayment\s+terms\b", 1.5),
        (r"\bsubtotal\b", 1.0),
        (r"\b(vat|tax)\b", 0.5),
    ],
    DocType.RECEIPT: [
        (r"\breceipt\b", 3.0),
        (r"\bthank\s+you\s+for\s+(your\s+)?(purchase|shopping|visit)", 2.5),
        (r"\b(cash|change|card)\s*(tendered|paid)?\b", 0.8),
        (r"\b(visa|mastercard|amex|debit)\b", 1.0),
        (r"\bcashier\b", 1.5),
        (r"\b(store|register)\s*#?\d*", 0.8),
        (r"\btotal\b", 0.5),
    ],
    DocType.BANK_STATEMENT: [
        (r"\b(bank|account)\s+statement\b", 4.0),
        (r"\bstatement\s+period\b", 3.0),
        (r"\b(opening|closing|beginning|ending)\s+balance\b", 3.0),
        (r"\baccount\s+(number|no)\b", 1.5),
        (r"\b(withdrawals?|deposits?)\b", 1.0),
        (r"\b(sort\s+code|routing\s+number|iban)\b", 1.5),
    ],
    DocType.CONTRACT: [
        (r"\bagreement\b", 2.5),
        (r"\bcontract\b", 2.5),
        (r"\b(this|the)\s+agreement\s+is\s+(made|entered)", 3.0),
        (r"\bparties\b", 1.5),
        (r"\bwhereas\b", 2.0),
        (r"\b(terms\s+and\s+conditions|governing\s+law|termination)\b", 1.5),
        (r"\b(signature|signed)\b", 1.0),
        (r"\beffective\s+date\b", 1.5),
    ],
    DocType.RESUME: [
        (r"\b(resume|résumé|curriculum\s+vitae|cv)\b", 3.0),
        (r"\b(work\s+|professional\s+)?experience\b", 1.5),
        (r"\beducation\b", 1.5),
        (r"\bskills\b", 1.5),
        (r"\b(objective|summary|profile)\b", 0.8),
        (r"\breferences\b", 0.8),
        (r"\b(linkedin|github)\b", 1.0),
    ],
    DocType.ID_DOCUMENT: [
        (r"\bpassport\b", 3.5),
        (r"\b(driver'?s?|driving)\s+licen[cs]e\b", 3.5),
        (r"\b(national\s+)?identity\s+card\b", 3.5),
        (r"\bdate\s+of\s+birth\b|\bdob\b", 2.0),
        (r"\b(date\s+of\s+)?expir(y|ation|es)\b", 1.5),
        (r"\bnationality\b", 2.0),
        (r"\bplace\s+of\s+birth\b", 2.0),
        (r"\bsex\b", 0.5),
    ],
}

_COMPILED = {
    doc_type: [(re.compile(p, re.IGNORECASE), w) for p, w in patterns]
    for doc_type, patterns in KEYWORDS.items()
}

MONTHS = {
    m: i + 1
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    )
}

_ISO_DATE = re.compile(r"\b(20\d{2}|19\d{2})-(\d{1,2})-(\d{1,2})\b")
_NUM_DATE = re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b")
_TEXT_DATE = re.compile(
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})\b",
    re.IGNORECASE,
)
_TEXT_DATE_DMY = re.compile(
    r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+(\d{4})\b",
    re.IGNORECASE,
)

CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY", "₱": "PHP", "₹": "INR"}
_AMOUNT = r"([0-9]{1,3}(?:[,][0-9]{3})*(?:\.[0-9]{2})|[0-9]+(?:\.[0-9]{2}))"
_TOTAL = re.compile(
    r"\b(grand\s+total|total\s+due|amount\s+due|balance\s+due|total|closing\s+balance|"
    r"ending\s+balance)\b[^0-9\n$€£¥₱₹]{0,20}"
    r"(?P<sym>[$€£¥₱₹])?\s*(?P<code>[A-Z]{3})?\s*" + _AMOUNT,
    re.IGNORECASE,
)
_CURRENCY_CODE = re.compile(r"\b(USD|EUR|GBP|JPY|PHP|INR|CAD|AUD|SGD|CHF)\b")
_REFERENCE = re.compile(
    r"\b(?:invoice|receipt|contract|agreement|order)\s*(?:no\.?|number|#)\s*[:#]?\s*"
    r"([A-Z0-9][A-Z0-9\-/]{2,30})",
    re.IGNORECASE,
)
_PARTY_LABEL = re.compile(
    r"^\s*(?:from|vendor|seller|merchant|issued\s+by|bank|company|name)\s*[:\-]\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)


def _safe_date(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def find_date(text: str) -> str | None:
    """Return the first recognizable date in the text as YYYY-MM-DD."""
    candidates: list[tuple[int, str]] = []
    for m in _ISO_DATE.finditer(text):
        if iso := _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3))):
            candidates.append((m.start(), iso))
    for m in _TEXT_DATE.finditer(text):
        month = MONTHS[m.group(1).lower()[:3]]
        if iso := _safe_date(int(m.group(3)), month, int(m.group(2))):
            candidates.append((m.start(), iso))
    for m in _TEXT_DATE_DMY.finditer(text):
        month = MONTHS[m.group(2).lower()[:3]]
        if iso := _safe_date(int(m.group(3)), month, int(m.group(1))):
            candidates.append((m.start(), iso))
    for m in _NUM_DATE.finditer(text):
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        # Ambiguous numeric dates: prefer month/day (US), fall back to day/month.
        iso = _safe_date(y, a, b) or _safe_date(y, b, a)
        if iso:
            candidates.append((m.start(), iso))
    return min(candidates)[1] if candidates else None


def find_amount(text: str) -> tuple[float | None, str | None]:
    best: tuple[float, str | None] | None = None
    for m in _TOTAL.finditer(text):
        value = float(m.group(m.lastindex or 0).replace(",", ""))
        currency = m.group("code") or CURRENCY_SYMBOLS.get(m.group("sym") or "")
        label = m.group(1).lower()
        # "Grand total" / "amount due" beat a plain "total" (which may be a subtotal line).
        if best is None or label != "total" or value >= best[0]:
            best = (value, currency)
    if best is None:
        return None, None
    value, currency = best
    if currency is None:
        code = _CURRENCY_CODE.search(text)
        if code:
            currency = code.group(1)
        else:
            sym = next((s for s in CURRENCY_SYMBOLS if s in text), None)
            currency = CURRENCY_SYMBOLS.get(sym) if sym else None
    return value, currency


def find_party(text: str) -> str | None:
    labelled = _PARTY_LABEL.search(text)
    if labelled:
        return labelled.group(1).strip()[:80]
    # Otherwise the first short, non-numeric line is usually the issuer's name.
    for line in text.splitlines()[:8]:
        clean = line.strip()
        if 2 < len(clean) <= 60 and not re.search(r"\d{3,}", clean):
            lowered = clean.lower()
            if not any(k in lowered for k in ("invoice", "receipt", "statement", "agreement")):
                return clean
    return None


_CONTRACT_PARTY = re.compile(
    r"\bbetween\s+(.{2,80}?)\s*(?:\(|,|\band\b)", re.IGNORECASE | re.DOTALL
)
_PERIOD_LINE = re.compile(r"^.*\b(statement\s+period|period)\b.*$", re.IGNORECASE | re.MULTILINE)


def find_contract_party(text: str) -> str | None:
    m = _CONTRACT_PARTY.search(text)
    return " ".join(m.group(1).split()) if m else None


def find_period_end(text: str) -> str | None:
    """For statements, the period's last date is the most useful date."""
    m = _PERIOD_LINE.search(text)
    if not m:
        return None
    line = m.group(0)
    dates = [find_date(line[i.start() :]) for i in re.finditer(r"\b(?:to|-|–|through)\b", line)]
    dates = [d for d in dates if d]
    return dates[-1] if dates else find_date(line)


def find_reference(text: str) -> str | None:
    m = _REFERENCE.search(text)
    return m.group(1) if m else None


class RulesClassifier:
    name = "rules"

    def classify(self, text: str) -> Classification:
        scores = {
            doc_type: sum(w for rx, w in patterns if rx.search(text))
            for doc_type, patterns in _COMPILED.items()
        }
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        (top_type, top), (_, second) = ranked[0], ranked[1]

        if top < 2.5:
            doc_type, confidence = DocType.UNKNOWN, 0.2
        else:
            doc_type = top_type
            strength = min(top / 8.0, 1.0)  # how much evidence
            margin = (top - second) / top  # how clearly it beats the runner-up
            confidence = round(min(0.95, 0.35 + 0.35 * strength + 0.3 * margin), 2)

        amount, currency = (None, None)
        if doc_type in {DocType.INVOICE, DocType.RECEIPT, DocType.BANK_STATEMENT}:
            amount, currency = find_amount(text)

        doc_date = None
        if doc_type is DocType.ID_DOCUMENT:
            # Only the expiry date is kept. Never the date of birth.
            expiry = re.search(r"^.*expir.*$", text, re.IGNORECASE | re.MULTILINE)
            doc_date = find_date(expiry.group(0)) if expiry else None
        elif doc_type is DocType.BANK_STATEMENT:
            doc_date = find_period_end(text)
        party: str | None = None
        if doc_type is DocType.CONTRACT:
            party = find_contract_party(text)
        if doc_type is not DocType.ID_DOCUMENT and party is None:
            party = find_party(text)

        fields = ExtractedFields(
            date=doc_date if doc_type is DocType.ID_DOCUMENT else doc_date or find_date(text),
            party=party,
            amount=amount,
            currency=currency,
            reference=None if doc_type is DocType.ID_DOCUMENT else find_reference(text),
        )
        return Classification(
            doc_type=doc_type, confidence=confidence, fields=fields, provider=self.name
        )
