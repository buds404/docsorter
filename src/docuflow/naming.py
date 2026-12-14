"""Standard file names and folder paths, built safely from extracted fields.

    Invoice_ABCTrading_2026-11-28.pdf
    Receipt_SunriseMart_2026-12-03.png
    BankStatement_BayviewSavingsBank_2026-11.pdf
    PurchaseOrder_XYZCompany_PO1024.pdf

Every name and folder is reduced to safe characters, so a value read from a document (or
typed by a user) can never create a path outside the output folder, a hidden file, or a
reserved Windows name.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import PurePosixPath

from docuflow.categories import Category, FieldKind
from docuflow.parsing import parse_date

_SAFE = re.compile(r"[^A-Za-z0-9]+")
_FOLDER_SAFE = re.compile(r"[^A-Za-z0-9 _\-]+")
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
_YYYY_MM = re.compile(r"^\{yyyy_mm:([a-z_]+)\}$")
ALLOWED_PLACEHOLDERS = {"year", "month", "month_name", "category"}
WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}  # fmt: skip
MAX_STEM = 120
MAX_FOLDER_DEPTH = 5


class InvalidNameError(ValueError):
    pass


def slug(value: str, max_len: int = 40) -> str:
    """ASCII-only, filesystem-safe CamelCase fragment, e.g. 'ABC Trading Co.' -> 'ABCTradingCo'."""
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    words = [w for w in _SAFE.split(ascii_value) if w]
    joined = "".join(w[:1].upper() + w[1:] for w in words)
    return joined[:max_len]


def _strip_company_suffix(name: str) -> str:
    """'ABC Trading Co.' -> 'ABC Trading', so names stay short and consistent."""
    return re.sub(
        r"[\s,]+(co|corp|corporation|inc|incorporated|ltd|limited|llc|plc|gmbh)\.?$",
        "",
        name.strip(),
        flags=re.IGNORECASE,
    )


def build_filename(
    category: Category,
    values: dict[str, str | None],
    extension: str,
    fallback_date: date,
    original_name: str | None = None,
) -> str:
    """The standard name for an approved document."""
    parts = [category.file_prefix]
    for part in category.name_parts:
        if m := _YYYY_MM.match(part):
            if d := parse_date(values.get(m.group(1))):
                parts.append(f"{d:%Y-%m}")
            continue
        value = values.get(part)
        if not value:
            continue
        spec = category.field(part)
        if spec is not None and spec.kind is FieldKind.DATE:
            if d := parse_date(value):
                parts.append(d.isoformat())
        elif fragment := slug(_strip_company_suffix(value)):
            parts.append(fragment)

    if len(parts) == 1:
        # Nothing usable was extracted: keep the original name so the file is recognizable.
        if original_name and (stem := slug(PurePosixPath(original_name).stem)):
            parts.append(stem)
        parts.append(fallback_date.isoformat())
    stem = "_".join(parts)[:MAX_STEM]
    return f"{stem}.{_safe_extension(extension)}"


def _safe_extension(extension: str) -> str:
    ext = _SAFE.sub("", extension.lower().lstrip("."))[:8]
    return ext or "bin"


def clean_user_filename(name: str, extension: str) -> str:
    """Validate a filename typed by a user. The extension always matches the real file type."""
    name = unicodedata.normalize("NFKC", name).strip()
    base = PurePosixPath(name.replace("\\", "/")).name  # drop any folder parts
    stem = base[: -len(PurePosixPath(base).suffix)] if PurePosixPath(base).suffix else base
    stem = re.sub(r"[^A-Za-z0-9 ._\-()]+", "", stem).strip(" .")
    stem = re.sub(r"\s+", " ", stem)[:MAX_STEM]
    if not stem or stem.upper().split(".")[0] in WINDOWS_RESERVED:
        raise InvalidNameError("Enter a valid file name")
    return f"{stem}.{_safe_extension(extension)}"


MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]  # fmt: skip


def validate_folder_template(template: str) -> str:
    """Check a folder template from the Settings page, and return it tidied up."""
    template = template.strip().replace("\\", "/")
    if template.startswith("/") or re.match(r"^[A-Za-z]:", template):
        raise InvalidNameError("Use a folder inside the documents folder, not a full path")
    template = template.strip("/")
    if not template:
        raise InvalidNameError("The folder cannot be empty")
    segments = [s.strip() for s in template.split("/")]
    if len(segments) > MAX_FOLDER_DEPTH:
        raise InvalidNameError(f"Use at most {MAX_FOLDER_DEPTH} folder levels")
    for segment in segments:
        unknown = set(_PLACEHOLDER.findall(segment)) - ALLOWED_PLACEHOLDERS
        if unknown:
            raise InvalidNameError(f"Unknown placeholder: {{{sorted(unknown)[0]}}}")
        literal = _PLACEHOLDER.sub("", segment)
        if not segment or segment in {".", ".."} or _FOLDER_SAFE.search(literal):
            raise InvalidNameError("Folder names may only use letters, numbers, spaces, - and _")
    return "/".join(segments)


def build_folder(template: str, category: Category, doc_date: date | None) -> str:
    """Fill in a folder template, e.g. 'Invoices/{year}/{month_name}' -> 'Invoices/2026/December'.

    Without a document date, the year and month folders are left out instead of guessed.
    """
    segments: list[str] = []
    for segment in validate_folder_template(template).split("/"):
        needs_date = bool(set(_PLACEHOLDER.findall(segment)) & {"year", "month", "month_name"})
        if needs_date and doc_date is None:
            continue
        filled = _PLACEHOLDER.sub(
            lambda m: {
                "year": f"{doc_date:%Y}" if doc_date else "",
                "month": f"{doc_date:%m}" if doc_date else "",
                "month_name": MONTH_NAMES[doc_date.month - 1] if doc_date else "",
                "category": category.plural,
            }[m.group(1)],
            segment,
        )
        filled = _FOLDER_SAFE.sub("", filled).strip()
        if filled:
            segments.append(filled)
    return "/".join(segments) or category.plural
