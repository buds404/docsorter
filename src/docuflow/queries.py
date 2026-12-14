"""Read-only queries for the dashboard, document lists, search and history."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import Select, and_, case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from docuflow.categories import CATEGORIES
from docuflow.db import Document, DocumentField, DocumentPage, DocumentStatus, ProcessingEvent

SORTABLE = {
    "created_at": Document.created_at,
    "processed_at": Document.processed_at,
    "doc_date": Document.doc_date,
    "total_amount": Document.total_amount,
    "party_name": Document.party_name,
    "original_name": Document.original_name,
    "confidence": Document.confidence,
    "category": Document.category,
    "status": Document.status,
}
MAX_PAGE_SIZE = 100


@dataclass
class DocumentQuery:
    q: str | None = None
    statuses: list[str] | None = None
    category: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    low_confidence: bool | None = None
    sort: str = "created_at"
    order: str = "desc"
    page: int = 1
    page_size: int = 25


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped.lower()}%"


def _filtered(query: DocumentQuery) -> Select[Any]:
    stmt = select(Document)
    if query.q and (term := query.q.strip()[:100]):
        pattern = _like(term)
        in_fields = (
            select(DocumentField.id)
            .where(
                DocumentField.document_id == Document.id,
                func.lower(DocumentField.value).like(pattern, escape="\\"),
            )
            .exists()
        )
        in_text = (
            select(DocumentPage.id)
            .where(
                DocumentPage.document_id == Document.id,
                func.lower(DocumentPage.text).like(pattern, escape="\\"),
            )
            .exists()
        )
        stmt = stmt.where(
            or_(
                func.lower(Document.original_name).like(pattern, escape="\\"),
                func.lower(Document.final_filename).like(pattern, escape="\\"),
                func.lower(Document.proposed_filename).like(pattern, escape="\\"),
                func.lower(Document.party_name).like(pattern, escape="\\"),
                in_fields,
                in_text,
            )
        )
    if query.statuses:
        stmt = stmt.where(Document.status.in_(query.statuses))
    if query.category:
        stmt = stmt.where(Document.category == query.category)
    if query.date_from:
        stmt = stmt.where(Document.doc_date >= query.date_from)
    if query.date_to:
        stmt = stmt.where(Document.doc_date <= query.date_to)
    if query.low_confidence is not None:
        stmt = stmt.where(Document.low_confidence.is_(query.low_confidence))
    return stmt


def list_documents(session: Session, query: DocumentQuery) -> tuple[list[Document], int]:
    stmt = _filtered(query)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    column = SORTABLE.get(query.sort, Document.created_at)
    ordered = column.desc() if query.order == "desc" else column.asc()
    # Empty values always sort last, then newest first as a tie-breaker.
    stmt = stmt.order_by(column.is_(None), ordered, Document.id.desc())
    page_size = max(1, min(query.page_size, MAX_PAGE_SIZE))
    page = max(1, query.page)
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    return list(session.scalars(stmt.options(selectinload(Document.fields)))), total


def get_document(session: Session, doc_id: int) -> Document | None:
    return session.scalar(
        select(Document)
        .where(Document.id == doc_id)
        .options(
            selectinload(Document.fields),
            selectinload(Document.pages),
            selectinload(Document.events),
        )
    )


def stats(session: Session) -> dict[str, Any]:
    by_status = dict(
        session.execute(select(Document.status, func.count()).group_by(Document.status)).all()
    )
    category_rows = session.execute(
        select(
            Document.category,
            func.count(),
            func.sum(case((Document.status == DocumentStatus.APPROVED, 1), else_=0)),
        )
        .where(Document.category.is_not(None), Document.status != DocumentStatus.REJECTED)
        .group_by(Document.category)
    ).all()
    counts = {key: (total, approved) for key, total, approved in category_rows}
    low = session.scalar(
        select(func.count()).where(
            and_(Document.status == DocumentStatus.NEEDS_REVIEW, Document.low_confidence)
        )
    )
    return {
        "total": sum(by_status.values()),
        "approved": by_status.get(DocumentStatus.APPROVED, 0),
        "needs_review": by_status.get(DocumentStatus.NEEDS_REVIEW, 0),
        "needs_review_low_confidence": low or 0,
        "failed": by_status.get(DocumentStatus.FAILED, 0),
        "in_progress": by_status.get(DocumentStatus.QUEUED, 0)
        + by_status.get(DocumentStatus.PROCESSING, 0),
        "rejected": by_status.get(DocumentStatus.REJECTED, 0),
        "by_category": [
            {
                "key": c.key,
                "label": c.plural,
                "total": counts.get(c.key, (0, 0))[0],
                "approved": int(counts.get(c.key, (0, 0))[1] or 0),
            }
            for c in CATEGORIES
        ],
    }


def recent_events(
    session: Session, limit: int = 50, page: int = 1, kind: str | None = None
) -> tuple[list[ProcessingEvent], int]:
    stmt = select(ProcessingEvent).where(ProcessingEvent.document_id.is_not(None))
    if kind:
        stmt = stmt.where(ProcessingEvent.kind == kind)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    limit = max(1, min(limit, MAX_PAGE_SIZE))
    rows = session.scalars(
        stmt.options(selectinload(ProcessingEvent.document))
        .order_by(ProcessingEvent.id.desc())
        .offset((max(1, page) - 1) * limit)
        .limit(limit)
    )
    return list(rows), total
