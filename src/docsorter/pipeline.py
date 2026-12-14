"""The processing pipeline: validate -> extract -> classify -> rename -> organize -> log."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from docsorter.classifiers import Classifier, build_chain, classify_with_fallback
from docsorter.config import Settings
from docsorter.db import STATUS_FAILED, STATUS_ORGANIZED, STATUS_REVIEW, Database
from docsorter.extract import UnsupportedFileError, detect_kind, extract_text
from docsorter.models import Classification, DocType, ExtractedFields
from docsorter.naming import build_folder, build_name, slug
from docsorter.storage import LocalStorage, Storage

logger = logging.getLogger(__name__)


class FileTooLargeError(ValueError):
    pass


@dataclass
class ProcessResult:
    document: dict[str, Any]
    duplicate: bool = False


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _privacy_filter(result: Classification) -> Classification:
    """Never keep names or numbers from identity documents, only the date."""
    if result.doc_type is DocType.ID_DOCUMENT:
        result.fields = ExtractedFields(date=result.fields.date)
    return result


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        db: Database | None = None,
        storage: Storage | None = None,
        chain: list[Classifier] | None = None,
    ) -> None:
        settings.ensure_dirs()
        self.settings = settings
        self.db = db or Database(settings.db_path)
        self.storage = storage or LocalStorage(settings.output)
        self.chain = chain if chain is not None else build_chain(settings)

    def process(
        self, path: Path, original_name: str | None = None, *, move: bool | None = None
    ) -> ProcessResult:
        """Process one file. `move=None` follows the KEEP_ORIGINALS setting."""
        original_name = Path(original_name or path.name).name[:255] or "upload"
        move = (not self.settings.keep_originals) if move is None else move

        size = path.stat().st_size
        if size > self.settings.max_file_bytes:
            raise FileTooLargeError(f"File is larger than {self.settings.max_file_mb} MB")
        if size == 0:
            raise UnsupportedFileError("File is empty")

        digest = sha256_of(path)
        if existing := self.db.find_by_hash(digest):
            logger.info("Skipping duplicate of document #%s", existing["id"])
            return ProcessResult(existing, duplicate=True)

        today = date.today()
        review_dir = self.settings.review_dir_name
        try:
            kind = detect_kind(path)
            extracted = extract_text(
                path, max_pages=self.settings.max_pages, ocr_enabled=self.settings.ocr_enabled
            )
        except UnsupportedFileError:
            raise
        except Exception as exc:  # corrupt or unreadable document
            logger.warning("Could not read %s: %s", original_name, type(exc).__name__)
            stored = self.storage.save(
                path, review_dir, _fallback_name(original_name, today), move=move
            )
            doc_id = self.db.insert(
                sha256=digest,
                original_name=original_name,
                stored_path=stored,
                status=STATUS_FAILED,
                error=f"Could not read the document ({type(exc).__name__})",
            )
            return ProcessResult(self.db.get(doc_id) or {})

        text = extracted.text[: self.settings.max_chars_for_ai]
        if not text.strip():
            result = Classification(doc_type=DocType.UNKNOWN, confidence=0.0, provider="none")
        else:
            result = _privacy_filter(classify_with_fallback(self.chain, text))

        needs_review = (
            result.doc_type is DocType.UNKNOWN
            or result.confidence < self.settings.confidence_threshold
        )
        folder = build_folder(result, today, review_dir if needs_review else None)
        filename = build_name(result, kind.value, today)
        if needs_review:
            filename = f"{Path(filename).stem}__{slug(Path(original_name).stem, 40) or 'file'}"
            filename += f".{kind.value}"

        stored = self.storage.save(path, folder, filename, move=move)
        doc_id = self.db.insert(
            sha256=digest,
            original_name=original_name,
            stored_path=stored,
            file_kind=kind.value,
            doc_type=result.doc_type.value,
            confidence=result.confidence,
            provider=result.provider,
            fields=result.fields.model_dump(),
            status=STATUS_REVIEW if needs_review else STATUS_ORGANIZED,
            used_ocr=int(extracted.used_ocr),
        )
        logger.info(
            "Processed document #%s as %s (%.0f%%)",
            doc_id,
            result.doc_type.value,
            result.confidence * 100,
        )
        return ProcessResult(self.db.get(doc_id) or {})

    def approve(self, doc_id: int, doc_type: DocType) -> dict[str, Any]:
        """A person confirms the type of a document from the review queue."""
        doc = self.db.get(doc_id)
        if doc is None:
            raise KeyError(doc_id)
        if not doc.get("stored_path") or not doc.get("file_kind"):
            raise ValueError("This document cannot be re-filed")
        result = _privacy_filter(
            Classification(
                doc_type=doc_type,
                confidence=1.0,
                fields=ExtractedFields(**doc["fields"]),
                provider="manual",
            )
        )
        today = date.today()
        folder = build_folder(result, today, None)
        filename = build_name(result, doc["file_kind"], today)
        stored = self.storage.relocate(doc["stored_path"], folder, filename)
        self.db.update(
            doc_id,
            stored_path=stored,
            doc_type=doc_type.value,
            confidence=1.0,
            provider="manual",
            fields=result.fields.model_dump(),
            status=STATUS_ORGANIZED,
        )
        return self.db.get(doc_id) or {}


def _fallback_name(original_name: str, today: date) -> str:
    stem, _, ext = original_name.rpartition(".")
    if not stem:
        stem, ext = original_name, ""
    safe_ext = slug(ext, 8).lower()
    name = f"{today.isoformat()}_Unreadable_{slug(stem) or 'file'}"
    return f"{name}.{safe_ext}" if safe_ext else name
