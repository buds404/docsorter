"""API request and response models. Responses list exactly what the web app needs: no
internal hashes and no file system paths outside the documents folder."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field, field_serializer

from docuflow.categories import CATEGORIES, get_category
from docuflow.db import Document, DocumentField, ProcessingEvent


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)  # SQLite drops the zone


class FieldOut(BaseModel):
    key: str
    label: str
    kind: str
    value: str | None
    original_value: str | None
    found: bool
    confidence: float
    page: int | None
    source_text: str | None
    uncertain: bool
    note: str | None
    edited: bool


class EventOut(BaseModel):
    id: int
    kind: str
    message: str
    created_at: datetime
    document_id: int | None = None
    document_name: str | None = None

    @field_serializer("created_at")
    def _ser(self, value: datetime) -> datetime | None:
        return _utc(value)


class PageOut(BaseModel):
    number: int
    text: str
    ocr: bool
    ocr_confidence: float | None


class DocumentSummary(BaseModel):
    id: int
    original_name: str
    file_kind: str | None
    size_bytes: int
    page_count: int | None
    source: str
    status: str
    category: str | None
    category_label: str | None
    confidence: float | None
    low_confidence: bool
    uncertain_fields: int
    provider: str | None
    ocr_status: str | None
    error: str | None
    warnings: list[str]
    proposed_filename: str | None
    proposed_folder: str | None
    custom_filename: bool
    final_filename: str | None
    final_path: str | None
    party_name: str | None
    reference: str | None
    doc_date: date | None
    total_amount: str | None
    currency: str | None
    auto_approved: bool
    created_at: datetime
    processed_at: datetime | None
    approved_at: datetime | None
    has_preview: bool

    @field_serializer("created_at", "processed_at", "approved_at")
    def _ser(self, value: datetime | None) -> datetime | None:
        return _utc(value)


class DocumentDetail(DocumentSummary):
    fields: list[FieldOut]
    pages: list[PageOut]
    events: list[EventOut]


def _field(field: DocumentField, category_key: str | None) -> FieldOut:
    spec = get_category(category_key).field(field.key)
    return FieldOut(
        key=field.key,
        label=spec.label if spec else field.key,
        kind=spec.kind.value if spec else "text",
        value=field.value,
        original_value=field.original_value,
        found=field.found,
        confidence=field.confidence,
        page=field.page,
        source_text=field.source_text,
        uncertain=field.uncertain,
        note=field.note,
        edited=field.edited,
    )


def summary(doc: Document) -> DocumentSummary:
    has_file = bool(doc.staged_path or doc.final_path)
    return DocumentSummary(
        id=doc.id,
        original_name=doc.original_name,
        file_kind=doc.file_kind,
        size_bytes=doc.size_bytes,
        page_count=doc.page_count,
        source=doc.source,
        status=doc.status,
        category=doc.category,
        category_label=get_category(doc.category).label if doc.category else None,
        confidence=doc.confidence,
        low_confidence=doc.low_confidence,
        uncertain_fields=sum(1 for f in doc.fields if f.uncertain),
        provider=doc.provider,
        ocr_status=doc.ocr_status,
        error=doc.error,
        warnings=list(doc.warnings or []),
        proposed_filename=doc.proposed_filename,
        proposed_folder=doc.proposed_folder,
        custom_filename=doc.custom_filename,
        final_filename=doc.final_filename,
        final_path=doc.final_path,
        party_name=doc.party_name,
        reference=doc.reference,
        doc_date=doc.doc_date,
        total_amount=f"{doc.total_amount:.2f}" if doc.total_amount is not None else None,
        currency=doc.currency,
        auto_approved=doc.auto_approved,
        created_at=doc.created_at,
        processed_at=doc.processed_at,
        approved_at=doc.approved_at,
        has_preview=has_file and doc.file_kind in {"pdf", "png", "jpg", "tiff"},
    )


def event_out(event: ProcessingEvent) -> EventOut:
    return EventOut(
        id=event.id,
        kind=event.kind,
        message=event.message,
        created_at=event.created_at,
        document_id=event.document_id,
        document_name=event.document.original_name if event.document else None,
    )


def detail(doc: Document) -> DocumentDetail:
    return DocumentDetail(
        **summary(doc).model_dump(),
        fields=[_field(f, doc.category) for f in doc.fields],
        pages=[
            PageOut(number=p.number, text=p.text, ocr=p.ocr, ocr_confidence=p.ocr_confidence)
            for p in doc.pages
        ],
        events=[event_out(e) for e in doc.events],
    )


def categories_out(folder_templates: dict[str, str]) -> list[dict[str, Any]]:
    return [
        {
            "key": c.key,
            "label": c.label,
            "plural": c.plural,
            "description": c.description,
            "file_prefix": c.file_prefix,
            "folder_template": folder_templates.get(c.key, c.folder_template),
            "default_folder_template": c.folder_template,
            "fields": [{"key": f.key, "label": f.label, "kind": f.kind.value} for f in c.fields],
        }
        for c in CATEGORIES
    ]


# ---------------------------------------------------------------- requests


class ReviewEdits(BaseModel):
    category: str | None = Field(default=None, max_length=40)
    fields: dict[str, Annotated[str | None, Field(max_length=300)]] | None = Field(
        default=None, max_length=40
    )
    filename: str | None = Field(default=None, max_length=200)


class RejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=200)


class FolderSettings(BaseModel):
    folders: dict[str, Annotated[str, Field(max_length=300)]] = Field(max_length=40)
