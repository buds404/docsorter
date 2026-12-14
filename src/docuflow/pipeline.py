"""The document workflow.

    ingest  ->  process  ->  review (edit)  ->  approve  ->  filed
                  |                     \\->  reject
                  \\-> failed  ->  retry

1. ingest:  validate the file (type from content, size, integrity), detect duplicates and
            copy it into the private staging folder under a random name. The original file
            is never renamed or moved at this point.
2. process: extract text page by page, classify, validate the extracted values and propose
            a file name and folder. The document then waits in the review queue.
3. review:  a person checks and corrects the category, the values and the file name.
4. approve: the file is moved from staging into its category folder, under its final name,
            without ever overwriting an existing file.

Each document is processed on its own, so one bad file never stops a batch.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, object_session

from docuflow.categories import OTHER, Category, FieldKind, get_category, is_category
from docuflow.classifiers import Classifier, build_chain, classify_with_fallback
from docuflow.config import Settings
from docuflow.db import (
    Database,
    Document,
    DocumentField,
    DocumentPage,
    DocumentStatus,
    FolderSetting,
    ProcessingEvent,
)
from docuflow.errors import (
    DocuFlowError,
    DocumentNotFoundError,
    DuplicateFileError,
    FieldValidationError,
    FileTooLargeError,
    InvalidStateError,
)
from docuflow.extract import (
    EmptyDocumentError,
    FileKind,
    OcrStatus,
    UnsupportedFileError,
    check_integrity,
    detect_kind,
    extract,
)
from docuflow.models import Classification
from docuflow.naming import build_filename, build_folder, clean_user_filename
from docuflow.parsing import parse_date
from docuflow.storage import LocalStorage
from docuflow.validation import normalize_value, validate

logger = logging.getLogger(__name__)

ALLOWED_KINDS = set(FileKind)
STALE_PROCESSING_MINUTES = 15


def utcnow() -> datetime:
    return datetime.now(UTC)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class IngestResult:
    document_id: int
    requeued: bool = False  # a previously rejected file was uploaded again


def _event(session: Session, doc: Document | None, kind: str, message: str, **details: Any) -> None:
    session.add(
        ProcessingEvent(
            document_id=doc.id if doc else None,
            kind=kind,
            message=message[:500],
            details=details or None,
        )
    )


def _summary(category: Category, values: dict[str, str | None]) -> dict[str, Any]:
    """The key facts shown in tables and used for search and sorting."""
    party = next(
        (
            values.get(f.key)
            for f in category.fields
            if f.key.endswith("_name") and values.get(f.key)
        ),
        None,
    )
    reference = next(
        (
            values.get(f.key)
            for f in category.fields
            if f.key.endswith("_number") and values.get(f.key)
        ),
        None,
    )
    money_keys = [f.key for f in category.fields if f.kind is FieldKind.MONEY]
    amount_key = (
        "total_amount" if "total_amount" in money_keys else (money_keys[-1] if money_keys else None)
    )
    amount: Decimal | None = None
    if amount_key and values.get(amount_key):
        try:
            amount = Decimal(values[amount_key] or "")
        except ArithmeticError:
            amount = None
    doc_date = parse_date(values.get(category.date_field)) if category.date_field else None
    return {
        "party_name": (party or None) and party[:200],
        "reference": (reference or None) and reference[:120],
        "doc_date": doc_date,
        "total_amount": amount,
        "currency": values.get("currency") if "currency" in category.field_keys else None,
    }


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        db: Database | None = None,
        chain: list[Classifier] | None = None,
    ) -> None:
        settings.ensure_dirs()
        self.settings = settings
        self.db = db or Database(settings.db_url)
        self.staging = LocalStorage(settings.staging)
        self.output = LocalStorage(settings.output)
        self.chain = chain if chain is not None else build_chain(settings)

    # ------------------------------------------------------------------ ingest

    def ingest(
        self,
        path: Path,
        original_name: str | None = None,
        *,
        source: str = "upload",
        move: bool = False,
    ) -> IngestResult:
        """Validate a file and queue it for processing.

        Raises FileTooLargeError, UnsupportedFileError or DuplicateFileError."""
        original_name = Path(original_name or path.name).name[:255] or "upload"
        size = path.stat().st_size
        if size > self.settings.max_file_bytes:
            raise FileTooLargeError(f"The file is larger than {self.settings.max_file_mb} MB")
        if size == 0:
            raise UnsupportedFileError("The file is empty")
        kind = detect_kind(path)
        if kind not in ALLOWED_KINDS:
            raise UnsupportedFileError("This file type is not supported")
        check_integrity(path, kind)
        digest = sha256_of(path)

        with self.db.session() as session:
            existing = session.scalar(select(Document).where(Document.sha256 == digest))
            if existing is not None and existing.status != DocumentStatus.REJECTED:
                raise DuplicateFileError(
                    f"This file was already uploaded as “{existing.original_name}”",
                    existing.id,
                )
            staged = self.staging.save(path, "", f"{uuid.uuid4().hex}.{kind.value}", move=move)
            if existing is not None:
                # A rejected document is uploaded again: give it a fresh start.
                self._reset(existing)
                existing.staged_path, existing.original_name = staged, original_name
                existing.status = DocumentStatus.QUEUED
                _event(session, existing, "uploaded", f"Uploaded again as {original_name}")
                return IngestResult(existing.id, requeued=True)
            doc = Document(
                sha256=digest,
                original_name=original_name,
                file_kind=kind.value,
                size_bytes=size,
                source=source,
                staged_path=staged,
                status=DocumentStatus.QUEUED,
                warnings=[],
            )
            session.add(doc)
            session.flush()
            _event(session, doc, "uploaded", f"Received {original_name}", source=source)
            return IngestResult(doc.id)

    # ----------------------------------------------------------------- process

    def process(self, doc_id: int) -> None:
        """Extract, classify and validate one document. Never raises for document problems:
        a document that cannot be processed is marked as failed with a clear reason."""
        with self.db.session() as session:
            # Claim the document atomically, so the web app and the folder watcher never
            # process the same document twice.
            claimed = session.execute(
                update(Document)
                .where(Document.id == doc_id, Document.status == DocumentStatus.QUEUED)
                .values(status=DocumentStatus.PROCESSING, updated_at=utcnow())
            ).rowcount
            if not claimed:
                return
            staged = self._get(session, doc_id).staged_path

        try:
            if not staged:
                raise InvalidStateError("The stored copy of this file is missing")
            extracted = extract(
                self.staging.absolute(staged),
                max_pages=self.settings.max_pages,
                ocr_enabled=self.settings.ocr_enabled,
            )
        except (UnsupportedFileError, EmptyDocumentError, InvalidStateError) as exc:
            self._fail(doc_id, str(exc))
            return
        except Exception as exc:
            logger.warning("Could not read document #%s: %s", doc_id, type(exc).__name__)
            self._fail(doc_id, "The document could not be read. It may be damaged.")
            return

        try:
            if extracted.text.strip():
                raw = classify_with_fallback(
                    self.chain, extracted.for_ai(self.settings.max_chars_for_ai)
                )
            else:  # OCR was needed but is not available
                raw = Classification(category=OTHER, confidence=0.0, provider="none")
            result = validate(raw, extracted.page_texts)
        except Exception:
            logger.exception("Classification failed for document #%s", doc_id)
            self._fail(doc_id, "The document could not be classified")
            return

        with self.db.session() as session:
            doc = self._get(session, doc_id)
            doc.page_count = extracted.page_count
            doc.ocr_status = extracted.ocr_status.value
            doc.warnings = list(extracted.warnings)
            doc.pages = [
                DocumentPage(
                    number=p.number, text=p.text, ocr=p.ocr, ocr_confidence=p.ocr_confidence
                )
                for p in extracted.pages
            ]
            self._apply_classification(doc, result)
            doc.status = DocumentStatus.NEEDS_REVIEW
            doc.processed_at = utcnow()
            doc.error = None
            _event(
                session,
                doc,
                "classified",
                f"Classified as {get_category(result.category).label} "
                f"({result.confidence:.0%} confidence)",
                provider=result.provider,
                ocr=extracted.ocr_status.value,
            )
            logger.info("Processed document #%s (%s)", doc_id, result.category)
            auto = (
                self.settings.auto_approve
                and not doc.low_confidence
                and extracted.ocr_status is not OcrStatus.LOW_QUALITY
            )
        if auto:
            self.approve(doc_id, auto=True)

    def _apply_classification(self, doc: Document, result: Classification) -> None:
        category = get_category(result.category)
        doc.category = category.key
        doc.confidence = result.confidence
        doc.provider = result.provider
        doc.fields = [
            DocumentField(
                key=f.key,
                value=f.value,
                original_value=f.value,
                found=f.found,
                confidence=f.confidence,
                page=f.page,
                source_text=f.source_text,
                uncertain=f.uncertain,
                note=f.note,
            )
            for f in result.fields.values()
        ]
        doc.custom_filename = False
        self.refresh(doc)

    def refresh(self, doc: Document) -> None:
        """Recompute the summary, confidence flag and proposed name after any change."""
        category = get_category(doc.category)
        values = {f.key: f.value for f in doc.fields}
        for key, value in _summary(category, values).items():
            setattr(doc, key, value)
        doc.low_confidence = (doc.confidence or 0) < self.settings.confidence_threshold or any(
            f.uncertain for f in doc.fields
        )
        if not doc.custom_filename:
            doc.proposed_filename = build_filename(
                category,
                values,
                doc.file_kind or "bin",
                (doc.created_at or utcnow()).date(),
                doc.original_name,
            )
        session = object_session(doc)
        doc.proposed_folder = build_folder(
            folder_template(session, category) if session else category.folder_template,
            category,
            doc.doc_date,
        )

    def _fail(self, doc_id: int, message: str) -> None:
        with self.db.session() as session:
            doc = self._get(session, doc_id)
            doc.status = DocumentStatus.FAILED
            doc.error = message[:500]
            doc.processed_at = utcnow()
            _event(session, doc, "failed", message)

    # ------------------------------------------------------------------ review

    def update(
        self,
        doc_id: int,
        *,
        category: str | None = None,
        fields: dict[str, str | None] | None = None,
        filename: str | None = None,
    ) -> None:
        """Save a reviewer's corrections without approving."""
        with self.db.session() as session:
            doc = self._get(session, doc_id)
            self._apply_edits(session, doc, category, fields, filename)

    def _apply_edits(
        self,
        session: Session,
        doc: Document,
        category_key: str | None,
        fields: dict[str, str | None] | None,
        filename: str | None,
    ) -> None:
        if doc.status != DocumentStatus.NEEDS_REVIEW:
            raise InvalidStateError("Only documents waiting for review can be changed")
        changed: list[str] = []

        if category_key and category_key != doc.category:
            if not is_category(category_key):
                raise FieldValidationError({"category": "Unknown category"})
            new = get_category(category_key)
            old = {f.key: f for f in doc.fields}
            # Keep values that the new category also uses (e.g. total amount, currency).
            # Reuse the existing rows, so values are not deleted and re-inserted.
            doc.fields = [
                old[spec.key] if spec.key in old
                else DocumentField(key=spec.key, found=False, note="Not found")
                for spec in new.fields
            ]  # fmt: skip
            changed.append(f"category: {get_category(doc.category).label} → {new.label}")
            doc.category = new.key
            doc.confidence = 1.0
            doc.provider = "reviewer"

        if fields:
            category = get_category(doc.category)
            errors: dict[str, str] = {}
            by_key = {f.key: f for f in doc.fields}
            for key, raw in fields.items():
                spec = category.field(key)
                if spec is None:
                    errors[key] = "Not a field of this category"
                    continue
                value: str | None = (raw or "").strip() or None
                if value is not None:
                    value, problem = normalize_value(spec, value)
                    if problem:
                        errors[key] = problem
                        continue
                field = by_key.get(key)
                if field is None:
                    field = DocumentField(key=key)
                    doc.fields.append(field)
                if field.value == value and not field.uncertain:
                    continue
                field.value = value
                field.found = value is not None
                field.edited = True
                field.uncertain = False
                field.confidence = 1.0
                field.note = "Checked by reviewer" if value is not None else "Marked as not present"
                changed.append(spec.label)
            if errors:
                raise FieldValidationError(errors)

        if filename is not None:
            cleaned = filename.strip()
            if cleaned:
                new_name = clean_user_filename(cleaned, doc.file_kind or "bin")
                if new_name != doc.proposed_filename:
                    doc.proposed_filename, doc.custom_filename = new_name, True
                    changed.append("file name")
            elif doc.custom_filename:
                doc.custom_filename = False  # back to the automatic name
                changed.append("file name")

        if changed:
            self.refresh(doc)
            _event(session, doc, "edited", "Corrected " + ", ".join(changed))

    def approve(
        self,
        doc_id: int,
        *,
        category: str | None = None,
        fields: dict[str, str | None] | None = None,
        filename: str | None = None,
        auto: bool = False,
    ) -> None:
        """Apply any last corrections, then file the document in its folder."""
        with self.db.session() as session:
            doc = self._get(session, doc_id)
            if category or fields or filename is not None:
                self._apply_edits(session, doc, category, fields, filename)
            if doc.status != DocumentStatus.NEEDS_REVIEW:
                raise InvalidStateError("This document is not waiting for review")
            if not doc.staged_path or not doc.proposed_filename:
                raise InvalidStateError("This document cannot be filed")
            self.refresh(doc)
            folder = doc.proposed_folder or get_category(doc.category).plural
            final = self.output.save(
                self.staging.absolute(doc.staged_path),
                folder,
                doc.proposed_filename,
                move=True,
            )
            doc.final_path = final
            doc.final_filename = Path(final).name
            doc.staged_path = None
            doc.status = DocumentStatus.APPROVED
            doc.approved_at = utcnow()
            doc.auto_approved = auto
            who = "Filed automatically" if auto else "Approved and filed"
            _event(session, doc, "approved", f"{who} as {final}")

    def reject(self, doc_id: int, reason: str | None = None) -> None:
        """Remove a document from the queue. Its staged copy is deleted; the original file
        (in the inbox or on the uploader's computer) is not touched."""
        with self.db.session() as session:
            doc = self._get(session, doc_id)
            if doc.status not in (DocumentStatus.NEEDS_REVIEW, DocumentStatus.FAILED):
                raise InvalidStateError("Only documents in review or failed can be rejected")
            if doc.staged_path:
                self.staging.delete(doc.staged_path)
                doc.staged_path = None
            doc.status = DocumentStatus.REJECTED
            note = (reason or "").strip()[:200]
            _event(session, doc, "rejected", "Rejected" + (f": {note}" if note else ""))

    def retry(self, doc_id: int) -> None:
        """Queue a failed (or already reviewed) document to be processed again."""
        with self.db.session() as session:
            doc = self._get(session, doc_id)
            if doc.status not in (DocumentStatus.FAILED, DocumentStatus.NEEDS_REVIEW):
                raise InvalidStateError("Only failed or unreviewed documents can be reprocessed")
            if not doc.staged_path:
                raise InvalidStateError("The stored copy of this file is missing")
            self._reset(doc)
            doc.status = DocumentStatus.QUEUED
            _event(session, doc, "retried", "Queued for processing again")

    @staticmethod
    def _reset(doc: Document) -> None:
        doc.fields, doc.pages = [], []
        doc.error = None
        doc.category = doc.provider = doc.confidence = None
        doc.proposed_filename = doc.proposed_folder = None
        doc.custom_filename = False
        doc.warnings = []

    # --------------------------------------------------------------- helpers

    def pending_ids(self) -> list[int]:
        """Documents waiting to be processed. Documents stuck in "processing" for a long
        time (the app stopped mid-way) are queued again first."""
        stale = utcnow() - timedelta(minutes=STALE_PROCESSING_MINUTES)
        with self.db.session() as session:
            session.execute(
                update(Document)
                .where(Document.status == DocumentStatus.PROCESSING, Document.updated_at < stale)
                .values(status=DocumentStatus.QUEUED)
            )
        with self.db.session() as session:
            return list(
                session.scalars(
                    select(Document.id)
                    .where(Document.status == DocumentStatus.QUEUED)
                    .order_by(Document.id)
                )
            )

    @staticmethod
    def _get(session: Session, doc_id: int) -> Document:
        doc = session.get(Document, doc_id)
        if doc is None:
            raise DocumentNotFoundError("Document not found")
        return doc


def folder_template(session: Session, category: Category) -> str:
    """The folder template for a category: the Settings page choice, or the default."""
    setting = session.get(FolderSetting, category.key)
    return setting.folder_template if setting else category.folder_template


def process_file(pipeline: Pipeline, path: Path, **kwargs: Any) -> int:
    """Ingest and process a file in one go (CLI and folder watcher)."""
    result = pipeline.ingest(path, **kwargs)
    pipeline.process(result.document_id)
    return result.document_id


__all__ = ["DocuFlowError", "IngestResult", "Pipeline", "process_file", "sha256_of"]
