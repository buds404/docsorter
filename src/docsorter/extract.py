"""File type detection (by content, not extension) and text extraction.

Security notes:
- The file type is decided from the file's first bytes ("magic bytes"). The extension
  the user supplied is never trusted.
- DOCX files are ZIP archives, so their total uncompressed size is checked before parsing
  to block "zip bombs".
- PDFs are limited to a maximum number of pages, and Pillow's built-in decompression-bomb
  protection stays on for images.
"""

from __future__ import annotations

import io
import logging
import shutil
import zipfile
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_DOCX_UNCOMPRESSED = 100 * 1024 * 1024  # 100 MB
MAX_DOCX_ENTRIES = 5000


class FileKind(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    PNG = "png"
    JPEG = "jpg"
    TIFF = "tiff"
    TEXT = "txt"

    @property
    def is_image(self) -> bool:
        return self in {FileKind.PNG, FileKind.JPEG, FileKind.TIFF}


class UnsupportedFileError(ValueError):
    """Raised when a file is not an allowed, well-formed document type."""


@dataclass
class ExtractedText:
    kind: FileKind
    text: str
    used_ocr: bool = False
    pages: int = 1


def detect_kind(path: Path) -> FileKind:
    """Identify the file type from its content."""
    with path.open("rb") as fh:
        head = fh.read(8192)

    if head.startswith(b"%PDF-"):
        return FileKind.PDF
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return FileKind.PNG
    if head.startswith(b"\xff\xd8\xff"):
        return FileKind.JPEG
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return FileKind.TIFF
    if head.startswith(b"PK\x03\x04"):
        if _is_docx(path):
            return FileKind.DOCX
        raise UnsupportedFileError("ZIP archive that is not a Word document")
    if head and b"\x00" not in head:
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as exc:
            # A multi-byte character may be cut at the 8 KB boundary.
            if exc.start < len(head) - 4:
                raise UnsupportedFileError("Unrecognized binary file") from exc
        return FileKind.TEXT
    raise UnsupportedFileError("Unrecognized or empty file")


def _is_docx(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            names = {i.filename for i in infos}
            if "word/document.xml" not in names or "[Content_Types].xml" not in names:
                return False
            if len(infos) > MAX_DOCX_ENTRIES:
                raise UnsupportedFileError("Word document has too many parts")
            if sum(i.file_size for i in infos) > MAX_DOCX_UNCOMPRESSED:
                raise UnsupportedFileError("Word document expands to an unsafe size")
            return True
    except zipfile.BadZipFile:
        return False


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None


def _ocr_image(image) -> str:  # type: ignore[no-untyped-def]
    import pytesseract

    return pytesseract.image_to_string(image.convert("RGB"), timeout=60)


def extract_text(path: Path, *, max_pages: int = 50, ocr_enabled: bool = True) -> ExtractedText:
    kind = detect_kind(path)
    use_ocr = ocr_enabled and ocr_available()

    if kind is FileKind.TEXT:
        text = path.read_text(encoding="utf-8", errors="replace")
        return ExtractedText(kind, text)

    if kind is FileKind.DOCX:
        import docx

        document = docx.Document(str(path))
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return ExtractedText(kind, "\n".join(parts))

    if kind.is_image:
        if not use_ocr:
            logger.warning("OCR is not available, so image text cannot be read")
            return ExtractedText(kind, "", used_ocr=False)
        from PIL import Image

        with Image.open(path) as img:
            return ExtractedText(kind, _ocr_image(img), used_ocr=True)

    # PDF
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    if reader.is_encrypted:
        raise UnsupportedFileError("Password-protected PDFs are not supported")
    pages = reader.pages[:max_pages]
    text = "\n".join((page.extract_text() or "") for page in pages)
    used_ocr = False

    # Scanned PDF: little or no text layer. OCR the embedded page images.
    if len(text.strip()) < 20 and use_ocr:
        from PIL import Image

        chunks: list[str] = []
        for page in pages:
            for image_file in page.images:
                with Image.open(io.BytesIO(image_file.data)) as img:
                    chunks.append(_ocr_image(img))
        if chunks:
            text = "\n".join(chunks)
            used_ocr = True

    return ExtractedText(kind, text, used_ocr=used_ocr, pages=len(pages))
