"""Build clean, safe file names and folder paths from extracted fields."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import PurePosixPath

from docsorter.models import Classification, DocType

_SAFE = re.compile(r"[^A-Za-z0-9]+")
_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
MAX_STEM = 120


def slug(value: str, max_len: int = 40) -> str:
    """ASCII-only, filesystem-safe CamelCase fragment, e.g. 'Acme Corp.' -> 'AcmeCorp'."""
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    words = [w for w in _SAFE.split(ascii_value) if w]
    joined = "".join(w[:1].upper() + w[1:] for w in words)
    return joined[:max_len]


def valid_date(value: str | None) -> date | None:
    if not value:
        return None
    m = _ISO.match(value.strip())
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def build_name(result: Classification, extension: str, fallback_date: date) -> str:
    """e.g. 2026-12-14_Invoice_AcmeCorp_INV-1001_1250.00USD.pdf"""
    fields = result.fields
    ext = extension.lower().lstrip(".")
    if result.doc_type is DocType.ID_DOCUMENT:
        # ID documents are named by processing date and expiry date only.
        expiry = valid_date(fields.date)
        suffix = f"_expires-{expiry.isoformat()}" if expiry else ""
        return f"{fallback_date.isoformat()}_IDDocument{suffix}.{ext}"

    doc_date = valid_date(fields.date) or fallback_date
    parts = [doc_date.isoformat(), result.doc_type.label]

    if fields.party and result.doc_type is not DocType.ID_DOCUMENT:
        if party := slug(fields.party):
            parts.append(party)
    if fields.reference and result.doc_type in {DocType.INVOICE, DocType.CONTRACT}:
        if ref := slug(fields.reference.replace("-", " "), 24):
            parts.append(ref)
    if fields.amount is not None and result.doc_type in {
        DocType.INVOICE,
        DocType.RECEIPT,
        DocType.BANK_STATEMENT,
    }:
        parts.append(f"{fields.amount:.2f}{fields.currency or ''}")

    stem = "_".join(parts)[:MAX_STEM]
    return f"{stem}.{ext}"


def build_folder(result: Classification, fallback_date: date, review_dir: str | None) -> str:
    """Relative folder such as 'Invoices/2026/12', or the review folder."""
    if review_dir:
        return review_dir
    if result.doc_type is DocType.ID_DOCUMENT:
        return result.doc_type.folder
    doc_date = valid_date(result.fields.date) or fallback_date
    return str(PurePosixPath(result.doc_type.folder, f"{doc_date:%Y}", f"{doc_date:%m}"))
