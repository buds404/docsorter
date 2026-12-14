"""Database tables.

documents          one row per uploaded file: where it is, what it is, and its status
document_fields    the extracted values, with evidence (page, source text, confidence)
document_pages     the extracted text of each page, for inspection and search
processing_events  the processing history: every step, edit, approval and error
folder_settings    per-category folder templates chosen on the Settings page
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class DocumentStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    FAILED = "failed"
    REJECTED = "rejected"


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    file_kind: Mapped[str | None] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    page_count: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(20), default="upload")  # upload|watcher|import

    status: Mapped[str] = mapped_column(String(20), index=True, default=DocumentStatus.QUEUED)
    category: Mapped[str | None] = mapped_column(String(40), index=True)
    confidence: Mapped[float | None] = mapped_column(Float)
    low_confidence: Mapped[bool] = mapped_column(Boolean, default=False)
    provider: Mapped[str | None] = mapped_column(String(80))
    ocr_status: Mapped[str | None] = mapped_column(String(20))
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(String(500))

    # Where the file is. Paths are relative to the staging / output folders.
    staged_path: Mapped[str | None] = mapped_column(String(500))
    final_path: Mapped[str | None] = mapped_column(String(500))
    proposed_filename: Mapped[str | None] = mapped_column(String(255))
    proposed_folder: Mapped[str | None] = mapped_column(String(300))
    final_filename: Mapped[str | None] = mapped_column(String(255))
    custom_filename: Mapped[bool] = mapped_column(Boolean, default=False)  # set by a reviewer
    auto_approved: Mapped[bool] = mapped_column(Boolean, default=False)

    # Summary of the key fields, copied from document_fields for fast search and sorting.
    party_name: Mapped[str | None] = mapped_column(String(200), index=True)
    reference: Mapped[str | None] = mapped_column(String(120))
    doc_date: Mapped[date | None] = mapped_column(Date, index=True)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    currency: Mapped[str | None] = mapped_column(String(3))

    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    processed_at: Mapped[datetime | None] = mapped_column()
    approved_at: Mapped[datetime | None] = mapped_column()
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    fields: Mapped[list[DocumentField]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentField.id"
    )
    pages: Mapped[list[DocumentPage]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentPage.number"
    )
    events: Mapped[list[ProcessingEvent]] = relationship(
        back_populates="document", order_by="ProcessingEvent.id"
    )


class DocumentField(Base):
    __tablename__ = "document_fields"
    __table_args__ = (UniqueConstraint("document_id", "key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(64))
    value: Mapped[str | None] = mapped_column(String(500))
    original_value: Mapped[str | None] = mapped_column(String(500))  # before any edit
    found: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    page: Mapped[int | None] = mapped_column(Integer)
    source_text: Mapped[str | None] = mapped_column(String(500))
    uncertain: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(String(200))
    edited: Mapped[bool] = mapped_column(Boolean, default=False)

    document: Mapped[Document] = relationship(back_populates="fields")


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (UniqueConstraint("document_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text, default="")
    ocr: Mapped[bool] = mapped_column(Boolean, default=False)
    ocr_confidence: Mapped[float | None] = mapped_column(Float)

    document: Mapped[Document] = relationship(back_populates="pages")


class ProcessingEvent(Base):
    __tablename__ = "processing_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[str] = mapped_column(String(30), index=True)
    message: Mapped[str] = mapped_column(String(500))
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)

    document: Mapped[Document | None] = relationship(back_populates="events")


class FolderSetting(Base):
    __tablename__ = "folder_settings"

    category: Mapped[str] = mapped_column(String(40), primary_key=True)
    folder_template: Mapped[str] = mapped_column(String(300))
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
