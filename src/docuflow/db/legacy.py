"""One-time import of the DocSorter v1 history (data/docsorter.db).

The v1 database and the v1 files are only read, never changed or moved:
- documents v1 already filed are listed as approved, pointing to their v1 location;
- documents v1 left in Needs_Review, or could not read, are copied into staging and
  processed again with the new extraction, so they show up in the review queue.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from pathlib import Path

from sqlalchemy import select

from docuflow.categories import LEGACY_CATEGORY_MAP, FieldKind, get_category
from docuflow.db.models import Document, DocumentField, DocumentStatus, ProcessingEvent
from docuflow.parsing import parse_date

logger = logging.getLogger(__name__)
MARKER = "legacy_import"
V1_OUTPUT = "organized"


def import_v1(pipeline, legacy_db: Path) -> int:  # type: ignore[no-untyped-def]
    """Import v1 documents once. Returns how many were imported."""
    if not legacy_db.is_file():
        return 0
    with pipeline.db.session() as session:
        if session.scalar(select(ProcessingEvent.id).where(ProcessingEvent.kind == MARKER)):
            return 0

    # Read-only connection: the v1 database is never modified.
    conn = sqlite3.connect(f"file:{legacy_db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM documents ORDER BY id").fetchall()
    except sqlite3.DatabaseError:
        logger.warning("The v1 database could not be read, so its history was not imported")
        return 0
    finally:
        conn.close()

    v1_root = (legacy_db.parent / V1_OUTPUT).resolve()
    imported = 0
    for row in rows:
        try:
            imported += _import_row(pipeline, dict(row), v1_root)
        except Exception:
            logger.exception("Skipped v1 document #%s", row["id"])

    with pipeline.db.session() as session:
        session.add(
            ProcessingEvent(kind=MARKER, message=f"Imported {imported} documents from DocSorter v1")
        )
    logger.info("Imported %s documents from DocSorter v1", imported)
    return imported


def _import_row(pipeline, row: dict, v1_root: Path) -> int:  # type: ignore[no-untyped-def]
    with pipeline.db.session() as session:
        if session.scalar(select(Document.id).where(Document.sha256 == row["sha256"])):
            return 0
        category = get_category(LEGACY_CATEGORY_MAP.get(row.get("doc_type") or "unknown"))
        stored = row.get("stored_path") or ""
        source = (v1_root / stored).resolve() if stored else None
        if source is not None and not source.is_relative_to(v1_root):
            source = None  # never follow a path outside the v1 folder

        doc = Document(
            sha256=row["sha256"],
            original_name=(row.get("original_name") or "document")[:255],
            file_kind=row.get("file_kind"),
            size_bytes=source.stat().st_size if source and source.is_file() else 0,
            source="import",
            category=category.key,
            confidence=row.get("confidence"),
            provider=row.get("provider"),
            warnings=[],
        )
        session.add(doc)

        if row.get("status") == "organized":
            doc.status = DocumentStatus.APPROVED
            doc.final_filename = Path(stored).name or None
            doc.fields = _fields(category, json.loads(row.get("fields_json") or "{}"))
            values = {f.key: f.value for f in doc.fields}
            doc.party_name = next((v for k, v in values.items() if k.endswith("_name") and v), None)
            doc.doc_date = parse_date(values.get(category.date_field or ""))
            doc.warnings = [f"Filed by DocSorter v1 in {V1_OUTPUT}/{stored}"]
            session.flush()
            session.add(
                ProcessingEvent(
                    document_id=doc.id,
                    kind="imported",
                    message=f"Imported from DocSorter v1 (filed as {V1_OUTPUT}/{stored})",
                )
            )
            return 1

        # Waiting for review or failed in v1: process again with the new pipeline.
        if source is None or not source.is_file():
            session.expunge(doc)
            return 0
        kind = row.get("file_kind") or source.suffix.lstrip(".") or "bin"
        doc.staged_path = pipeline.staging.save(
            source, "", f"{uuid.uuid4().hex}.{kind}", move=False
        )
        doc.status = DocumentStatus.QUEUED
        session.flush()
        session.add(
            ProcessingEvent(
                document_id=doc.id, kind="imported", message="Imported from DocSorter v1 for review"
            )
        )
        return 1


def _fields(category, old: dict) -> list[DocumentField]:  # type: ignore[no-untyped-def]
    """Map the v1 fields (date, party, amount, currency, reference) onto the new ones."""
    mapped: dict[str, str | None] = {}
    for spec in category.fields:
        if spec.key == category.date_field:
            mapped[spec.key] = old.get("date")
        elif spec.key.endswith("_name") and not any(k.endswith("_name") for k in mapped):
            mapped[spec.key] = old.get("party")
        elif spec.key.endswith("_number"):
            mapped.setdefault(spec.key, old.get("reference"))
        elif spec.kind is FieldKind.MONEY and spec.key in {"total_amount", "closing_balance"}:
            amount = old.get("amount")
            mapped[spec.key] = f"{amount:.2f}" if isinstance(amount, int | float) else None
        elif spec.kind is FieldKind.CURRENCY:
            mapped[spec.key] = old.get("currency")
    return [
        DocumentField(
            key=spec.key,
            value=(value := mapped.get(spec.key)),
            original_value=value,
            found=value is not None,
            confidence=1.0 if value is not None else 0.0,
            note="Imported from DocSorter v1" if value is not None else "Not found",
        )
        for spec in category.fields
    ]
