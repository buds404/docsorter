"""JSON API routes for documents, review actions, categories, history and settings."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from docuflow.categories import category_keys, get_category, is_category
from docuflow.db import Document, DocumentStatus, FolderSetting
from docuflow.errors import DocumentNotFoundError, FieldValidationError
from docuflow.extract import FileKind, UnsupportedFileError, render_preview
from docuflow.naming import InvalidNameError, validate_folder_template
from docuflow.queries import DocumentQuery, get_document, list_documents, recent_events, stats
from docuflow.web import schemas

if TYPE_CHECKING:
    from docuflow.pipeline import Pipeline
    from docuflow.web.app import Auth
    from docuflow.worker import Worker

STATUSES = {s.value for s in DocumentStatus}


def build_router(pipeline: Pipeline, worker: Worker, auth: Auth) -> APIRouter:
    db = pipeline.db
    settings = pipeline.settings
    read = [Depends(auth.read)]
    write = [Depends(auth.write)]
    router = APIRouter(prefix="/api")

    def _detail(doc_id: int) -> schemas.DocumentDetail:
        with db.session() as session:
            doc = get_document(session, doc_id)
            if doc is None:
                raise DocumentNotFoundError("Document not found")
            return schemas.detail(doc)

    def _folder_templates() -> dict[str, str]:
        with db.session() as session:
            return {s.category: s.folder_template for s in session.scalars(select(FolderSetting))}

    # ------------------------------------------------------------- dashboard

    @router.get("/stats", dependencies=read)
    def dashboard() -> dict[str, Any]:
        with db.session() as session:
            data = stats(session)
            recent, _ = list_documents(session, DocumentQuery(page_size=6))
            events, _ = recent_events(session, limit=8)
            data["recent_documents"] = [schemas.summary(d) for d in recent]
            data["recent_events"] = [schemas.event_out(e) for e in events]
        return data

    # ------------------------------------------------------------- documents

    @router.get("/documents", dependencies=read)
    def documents(
        q: Annotated[str | None, Query(max_length=100)] = None,
        status: Annotated[list[str] | None, Query()] = None,
        category: Annotated[str | None, Query(max_length=40)] = None,
        date_from: date | None = None,
        date_to: date | None = None,
        low_confidence: bool | None = None,
        sort: Literal[
            "created_at",
            "processed_at",
            "doc_date",
            "total_amount",
            "party_name",
            "original_name",
            "confidence",
            "category",
            "status",
        ] = "created_at",
        order: Literal["asc", "desc"] = "desc",
        page: Annotated[int, Query(ge=1, le=10_000)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    ) -> dict[str, Any]:
        statuses = [s for s in (status or []) if s in STATUSES] or None
        query = DocumentQuery(
            q=q,
            statuses=statuses,
            category=category if is_category(category) else None,
            date_from=date_from,
            date_to=date_to,
            low_confidence=low_confidence,
            sort=sort,
            order=order,
            page=page,
            page_size=page_size,
        )
        with db.session() as session:
            items, total = list_documents(session, query)
            return {
                "items": [schemas.summary(d) for d in items],
                "total": total,
                "page": page,
                "page_size": page_size,
            }

    @router.get("/documents/{doc_id}", dependencies=read)
    def document(doc_id: int) -> schemas.DocumentDetail:
        return _detail(doc_id)

    def _file_of(doc_id: int) -> tuple[Any, FileKind, str]:
        with db.session() as session:
            doc = session.get(Document, doc_id)
            if doc is None:
                raise DocumentNotFoundError("Document not found")
            if doc.staged_path:
                path = pipeline.staging.absolute(doc.staged_path)
            elif doc.final_path:
                path = pipeline.output.absolute(doc.final_path)
            else:
                raise HTTPException(status_code=404, detail="The file is no longer available")
            name = doc.final_filename or doc.original_name
            kind = FileKind(doc.file_kind) if doc.file_kind in set(FileKind) else None
        if kind is None or not path.is_file():
            raise HTTPException(status_code=404, detail="The file is no longer available")
        return path, kind, name

    @router.get("/documents/{doc_id}/preview/{page}", dependencies=read)
    async def preview(doc_id: int, page: Annotated[int, Path(ge=1, le=1000)]) -> Response:
        """One page of the document as a PNG image."""
        path, kind, _ = _file_of(doc_id)
        try:
            png = await run_in_threadpool(render_preview, path, kind, page)
        except IndexError as exc:
            raise HTTPException(status_code=404, detail="Page not found") from exc
        except UnsupportedFileError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        return Response(
            png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"}
        )

    @router.get("/documents/{doc_id}/file", dependencies=read)
    def download(doc_id: int) -> FileResponse:
        """Download the file. Always as an attachment, never rendered by the browser."""
        path, kind, name = _file_of(doc_id)
        return FileResponse(
            path,
            media_type=kind.media_type,
            filename=name,
            content_disposition_type="attachment",
            headers={"Content-Security-Policy": "default-src 'none'; sandbox"},
        )

    # --------------------------------------------------------------- review

    @router.patch("/documents/{doc_id}", dependencies=write)
    def edit(doc_id: int, body: schemas.ReviewEdits) -> schemas.DocumentDetail:
        try:
            pipeline.update(
                doc_id, category=body.category, fields=body.fields, filename=body.filename
            )
        except InvalidNameError as exc:
            raise FieldValidationError({"filename": str(exc)}) from exc
        return _detail(doc_id)

    @router.post("/documents/{doc_id}/approve", dependencies=write)
    def approve(doc_id: int, body: schemas.ReviewEdits | None = None) -> schemas.DocumentDetail:
        body = body or schemas.ReviewEdits()
        try:
            pipeline.approve(
                doc_id, category=body.category, fields=body.fields, filename=body.filename
            )
        except InvalidNameError as exc:
            raise FieldValidationError({"filename": str(exc)}) from exc
        return _detail(doc_id)

    @router.post("/documents/{doc_id}/reject", dependencies=write)
    def reject(doc_id: int, body: schemas.RejectRequest | None = None) -> schemas.DocumentDetail:
        pipeline.reject(doc_id, (body or schemas.RejectRequest()).reason)
        return _detail(doc_id)

    @router.post("/documents/{doc_id}/retry", dependencies=write)
    def retry(doc_id: int) -> schemas.DocumentDetail:
        pipeline.retry(doc_id)
        worker.submit(doc_id)
        return _detail(doc_id)

    # ----------------------------------------------------- categories, history

    @router.get("/categories", dependencies=read)
    def categories() -> list[dict[str, Any]]:
        return schemas.categories_out(_folder_templates())

    @router.get("/events", dependencies=read)
    def events(
        page: Annotated[int, Query(ge=1, le=10_000)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 50,
        kind: Annotated[str | None, Query(max_length=30)] = None,
    ) -> dict[str, Any]:
        with db.session() as session:
            items, total = recent_events(session, limit=page_size, page=page, kind=kind)
            return {
                "items": [schemas.event_out(e) for e in items],
                "total": total,
                "page": page,
                "page_size": page_size,
            }

    # --------------------------------------------------------------- settings

    @router.get("/settings", dependencies=read)
    def get_settings_view() -> dict[str, Any]:
        """Current configuration. Secrets are never returned, only whether they are set."""
        from docuflow.extract import ocr_available

        claude_key = settings.anthropic_api_key
        return {
            "providers": settings.provider_list,
            "ollama_model": settings.ollama_model,
            "claude_model": settings.claude_model,
            "claude_configured": bool(claude_key and claude_key.get_secret_value()),
            "redact_pii": settings.redact_pii,
            "confidence_threshold": settings.confidence_threshold,
            "auto_approve": settings.auto_approve,
            "keep_originals": settings.keep_originals,
            "ocr_enabled": settings.ocr_enabled,
            "ocr_available": ocr_available(),
            "max_file_mb": settings.max_file_mb,
            "max_pages": settings.max_pages,
            "storage": {
                "documents": str(settings.output),
                "inbox": str(settings.inbox),
                "database": "PostgreSQL" if settings.db_url.startswith("postgres") else "SQLite",
            },
            "categories": schemas.categories_out(_folder_templates()),
        }

    @router.put("/settings/folders", dependencies=write)
    def set_folders(body: schemas.FolderSettings) -> list[dict[str, Any]]:
        """Choose the folder template for each category. Applies to documents approved
        from now on; documents already filed stay where they are."""
        errors: dict[str, str] = {}
        cleaned: dict[str, str] = {}
        for key, template in body.folders.items():
            if key not in category_keys():
                errors[key] = "Unknown category"
                continue
            try:
                cleaned[key] = validate_folder_template(template)
            except InvalidNameError as exc:
                errors[key] = str(exc)
        if errors:
            raise FieldValidationError(errors)
        with db.session() as session:
            for key, template in cleaned.items():
                setting = session.get(FolderSetting, key)
                if template == get_category(key).folder_template:
                    if setting is not None:
                        session.delete(setting)  # back to the default
                elif setting is None:
                    session.add(FolderSetting(category=key, folder_template=template))
                else:
                    setting.folder_template = template
        _refresh_review_folders()
        return schemas.categories_out(_folder_templates())

    def _refresh_review_folders() -> None:
        """Documents waiting for review show the new folder straight away."""
        with db.session() as session:
            for doc in session.scalars(
                select(Document).where(Document.status == DocumentStatus.NEEDS_REVIEW)
            ):
                pipeline.refresh(doc)

    return router
