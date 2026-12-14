"""Web dashboard and JSON API.

Security:
- Binds to 127.0.0.1 by default and only accepts the Host names in ALLOWED_HOSTS
  (blocks DNS-rebinding attacks).
- Every state-changing request needs a CSRF token that is embedded in the dashboard page,
  so other websites cannot upload files through your browser.
- Optional API token (DOCSORTER_API_TOKEN) for scripts and for non-local deployments.
- Uploads are streamed to disk with a hard size limit, and their type is verified from
  their content before processing.
- Strict security headers (Content-Security-Policy, no framing, no MIME sniffing).
"""

from __future__ import annotations

import hmac
import logging
import secrets
import tempfile
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from docsorter import __version__
from docsorter.config import Settings, get_settings
from docsorter.db import STATUS_REVIEW
from docsorter.extract import UnsupportedFileError
from docsorter.models import DocType
from docsorter.pipeline import FileTooLargeError, Pipeline

logger = logging.getLogger(__name__)
HERE = Path(__file__).parent
MAX_FILES_PER_REQUEST = 20
CHUNK = 1024 * 1024

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class ApproveRequest(BaseModel):
    doc_type: DocType


def create_app(settings: Settings | None = None, pipeline: Pipeline | None = None) -> FastAPI:
    settings = settings or get_settings()
    pipeline = pipeline or Pipeline(settings)
    csrf_token = secrets.token_urlsafe(32)
    templates = Jinja2Templates(directory=str(HERE / "templates"))  # autoescape is on
    upload_tmp = settings.data_dir.resolve() / "tmp"
    upload_tmp.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="DocSorter", version=__version__, docs_url="/api/docs", redoc_url=None)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=[h.strip() for h in settings.allowed_hosts.split(",") if h.strip()],
    )
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response

    def check_auth(
        x_csrf_token: Annotated[str | None, Header()] = None,
        authorization: Annotated[str | None, Header()] = None,
    ) -> None:
        # With an API token configured, the token is required. Browsers never attach an
        # Authorization header on their own, so this also protects against CSRF.
        if settings.api_token is not None:
            check_read(authorization)
            return
        if not x_csrf_token or not hmac.compare_digest(x_csrf_token, csrf_token):
            raise HTTPException(status_code=403, detail="Missing or invalid CSRF token")

    def check_read(authorization: Annotated[str | None, Header()] = None) -> None:
        if settings.api_token is None:
            return
        expected = f"Bearer {settings.api_token.get_secret_value()}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Missing or invalid API token")

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "csrf_token": csrf_token,
                "doc_types": [t.value for t in DocType if t is not DocType.UNKNOWN],
                "providers": settings.provider_list,
                "token_required": settings.api_token is not None,
                "version": __version__,
            },
        )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/stats", dependencies=[Depends(check_read)])
    def stats() -> dict[str, Any]:
        return pipeline.db.stats()

    @app.get("/api/documents", dependencies=[Depends(check_read)])
    def documents(status: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 1000))
        return [_public(d) for d in pipeline.db.list(status=status, limit=limit)]

    @app.get("/api/review", dependencies=[Depends(check_read)])
    def review_queue() -> list[dict[str, Any]]:
        return [_public(d) for d in pipeline.db.list(status=STATUS_REVIEW)]

    @app.post("/api/upload", dependencies=[Depends(check_auth)])
    async def upload(files: Annotated[list[UploadFile], File()]) -> dict[str, Any]:
        if not files:
            raise HTTPException(status_code=400, detail="No files uploaded")
        if len(files) > MAX_FILES_PER_REQUEST:
            raise HTTPException(
                status_code=400, detail=f"Upload at most {MAX_FILES_PER_REQUEST} files at once"
            )
        results: list[dict[str, Any]] = []
        for upload_file in files:
            name = Path(upload_file.filename or "upload").name[:255]
            tmp = await _save_limited(upload_file, upload_tmp, settings.max_file_bytes)
            if tmp is None:
                results.append({"file": name, "ok": False, "error": "File is too large"})
                continue
            try:
                # AI calls can be slow: run in a worker thread so the server stays responsive.
                result = await run_in_threadpool(
                    pipeline.process, tmp, original_name=name, move=True
                )
                results.append(
                    {
                        "file": name,
                        "ok": True,
                        "duplicate": result.duplicate,
                        "document": _public(result.document),
                    }
                )
            except (UnsupportedFileError, FileTooLargeError) as exc:
                results.append({"file": name, "ok": False, "error": str(exc)})
            except Exception:
                logger.exception("Upload processing failed")
                results.append({"file": name, "ok": False, "error": "Processing failed"})
            finally:
                tmp.unlink(missing_ok=True)
        return {"results": results}

    @app.post("/api/documents/{doc_id}/approve", dependencies=[Depends(check_auth)])
    def approve(doc_id: int, body: ApproveRequest) -> dict[str, Any]:
        if body.doc_type is DocType.UNKNOWN:
            raise HTTPException(status_code=400, detail="Choose a document type")
        try:
            return _public(pipeline.approve(doc_id, body.doc_type))
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    return app


async def _save_limited(upload: UploadFile, directory: Path, limit: int) -> Path | None:
    """Stream an upload to a private temp file. Returns None if it exceeds `limit`."""
    fd, raw_path = tempfile.mkstemp(dir=directory, prefix="upload-")
    path = Path(raw_path)
    written = 0
    with open(fd, "wb") as out:
        while chunk := await upload.read(CHUNK):
            written += len(chunk)
            if written > limit:
                break
            out.write(chunk)
    if written > limit:
        path.unlink(missing_ok=True)
        return None
    return path


def _public(doc: dict[str, Any]) -> dict[str, Any]:
    """Fields that are safe to return from the API (no internal hashes)."""
    keys = (
        "id",
        "original_name",
        "stored_path",
        "file_kind",
        "doc_type",
        "confidence",
        "provider",
        "fields",
        "status",
        "used_ocr",
        "error",
        "created_at",
        "updated_at",
    )
    return {k: doc.get(k) for k in keys}
