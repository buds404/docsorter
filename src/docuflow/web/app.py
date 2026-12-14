"""The web app: JSON API plus the React front end.

Security:
- Binds to 127.0.0.1 by default and only accepts the Host names in ALLOWED_HOSTS
  (blocks DNS-rebinding attacks).
- Every state-changing request needs a CSRF token. The front end reads it from
  /api/session; other websites cannot, because the API sends no CORS headers.
- Optional API token (DOCUFLOW_API_TOKEN) for scripts and for non-local deployments. When
  it is set, every API call needs it, including reads and previews.
- Uploads are streamed to disk with a hard size limit, and their type is verified from
  their content before anything else happens.
- Files are only ever served from the staging and documents folders, by document id,
  never by a path supplied in the request.
- Strict security headers (Content-Security-Policy, no framing, no MIME sniffing).
- Error messages never include document contents or file system paths.
"""

from __future__ import annotations

import hmac
import logging
import secrets
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from docuflow import __version__
from docuflow.config import Settings, get_settings
from docuflow.errors import DocuFlowError, DuplicateFileError, FieldValidationError
from docuflow.pipeline import Pipeline
from docuflow.web.api import build_router
from docuflow.worker import Worker

logger = logging.getLogger(__name__)
HERE = Path(__file__).parent
FRONTEND = HERE / "static" / "app"
CHUNK = 1024 * 1024

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; "
        "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

NOT_BUILT = """<!doctype html><html lang="en"><meta charset="utf-8"><title>DocuFlow AI</title>
<body style="font-family:system-ui;margin:4rem;color:#18181b">
<h1>DocuFlow AI</h1><p>The web app has not been built yet. Run
<code>npm ci &amp;&amp; npm run build</code> in the <code>frontend</code> folder, or use Docker.
The API is running: see <a href="/api/docs">/api/docs</a>.</p></body></html>"""


class Auth:
    """CSRF and API-token checks, used as FastAPI dependencies."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.csrf_token = secrets.token_urlsafe(32)

    def read(self, authorization: Annotated[str | None, Header()] = None) -> None:
        if self.settings.api_token is None:
            return
        expected = f"Bearer {self.settings.api_token.get_secret_value()}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="Missing or invalid API token")

    def write(
        self,
        x_csrf_token: Annotated[str | None, Header()] = None,
        authorization: Annotated[str | None, Header()] = None,
    ) -> None:
        # With an API token configured, the token is required. Browsers never attach an
        # Authorization header on their own, so this also protects against CSRF.
        if self.settings.api_token is not None:
            self.read(authorization)
            return
        if not x_csrf_token or not hmac.compare_digest(x_csrf_token, self.csrf_token):
            raise HTTPException(status_code=403, detail="Missing or invalid CSRF token")


def create_app(settings: Settings | None = None, pipeline: Pipeline | None = None) -> FastAPI:
    settings = settings or get_settings()
    pipeline = pipeline or Pipeline(settings)
    worker = Worker(pipeline, settings.workers)
    auth = Auth(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        from docuflow.db.legacy import import_v1

        await run_in_threadpool(import_v1, pipeline, settings.legacy_db_path)
        resumed = worker.resume_pending()
        if resumed:
            logger.info("Resumed %s queued documents", resumed)
        yield
        worker.shutdown()

    app = FastAPI(
        title="DocuFlow AI",
        version=__version__,
        description="Upload, read, classify, review and file accounting documents.",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.pipeline, app.state.worker, app.state.auth = pipeline, worker, auth
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=[h.strip() for h in settings.allowed_hosts.split(",") if h.strip()],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        if request.url.path.startswith("/api/docs"):
            # Swagger UI needs its own CDN assets and an inline script.
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data: https://fastapi.tiangolo.com; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "frame-ancestors 'none'"
            )
        return response

    @app.exception_handler(DocuFlowError)
    async def docuflow_error(_: Request, exc: DocuFlowError) -> JSONResponse:
        body: dict[str, Any] = {"detail": str(exc)}
        if isinstance(exc, FieldValidationError):
            body["errors"] = exc.errors
        if isinstance(exc, DuplicateFileError):
            body["existing_id"] = exc.existing_id
        return JSONResponse(body, status_code=exc.status_code)

    @app.get("/api/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/session", dependencies=[Depends(auth.read)])
    def session_info() -> dict[str, Any]:
        """Bootstraps the web app: CSRF token and display settings. Same-origin only."""
        return {
            "csrf_token": auth.csrf_token,
            "token_required": settings.api_token is not None,
            "version": __version__,
            "max_file_mb": settings.max_file_mb,
            "max_files_per_upload": settings.max_files_per_upload,
        }

    @app.post("/api/upload", dependencies=[Depends(auth.write)])
    async def upload(files: Annotated[list[UploadFile], File()]) -> dict[str, Any]:
        """Upload one or more files. Each file is checked and queued on its own, so one
        bad file never stops the others."""
        if not files:
            raise HTTPException(status_code=400, detail="No files uploaded")
        if len(files) > settings.max_files_per_upload:
            raise HTTPException(
                status_code=400,
                detail=f"Upload at most {settings.max_files_per_upload} files at once",
            )
        results: list[dict[str, Any]] = []
        for upload_file in files:
            name = Path((upload_file.filename or "upload").replace("\\", "/")).name[:255]
            tmp = await _save_limited(upload_file, settings.tmp, settings.max_file_bytes)
            if tmp is None:
                results.append(
                    {
                        "file": name,
                        "ok": False,
                        "error": f"The file is larger than {settings.max_file_mb} MB",
                    }
                )
                continue
            try:
                result = await run_in_threadpool(
                    pipeline.ingest, tmp, original_name=name, move=True
                )
                worker.submit(result.document_id)
                results.append({"file": name, "ok": True, "document_id": result.document_id})
            except DuplicateFileError as exc:
                results.append(
                    {
                        "file": name,
                        "ok": False,
                        "duplicate": True,
                        "existing_id": exc.existing_id,
                        "error": str(exc),
                    }
                )
            except DocuFlowError as exc:
                results.append({"file": name, "ok": False, "error": str(exc)})
            except Exception:
                logger.exception("Upload failed")
                results.append({"file": name, "ok": False, "error": "The upload failed"})
            finally:
                tmp.unlink(missing_ok=True)
        return {"results": results}

    app.include_router(build_router(pipeline, worker, auth))

    # ----------------------------------------------------------- front end
    if (FRONTEND / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str) -> Response:
        if path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        index = FRONTEND / "index.html"
        static = (FRONTEND / path).resolve()
        if path and static.is_file() and static.is_relative_to(FRONTEND.resolve()):
            return FileResponse(static)  # favicon and other root files
        if index.is_file():
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return HTMLResponse(NOT_BUILT)

    return app


async def _save_limited(upload: UploadFile, directory: Path, limit: int) -> Path | None:
    """Stream an upload to a private temp file. Returns None if it exceeds `limit`."""
    directory.mkdir(parents=True, exist_ok=True)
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
