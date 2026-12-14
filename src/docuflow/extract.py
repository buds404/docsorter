"""File type detection (by content, not extension) and page-by-page text extraction.

- Digital PDFs: the text layer is read directly with pypdfium2 (Google's PDFium engine).
- Scanned PDFs and images: pages are cleaned up with OpenCV (see preprocess.py), turned
  upright with Tesseract's orientation detection, and read with Tesseract OCR.
- Word and plain-text files are read directly.

Text is kept per page, so every extracted value can point back to the page it came from.

Security notes:
- The file type is decided from the file's first bytes ("magic bytes"). The extension the
  user supplied is never trusted.
- DOCX files are ZIP archives, so their total uncompressed size is checked before parsing
  to block "zip bombs".
- Pages are capped (MAX_PAGES setting) and Pillow's decompression-bomb protection stays on.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import zipfile
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from PIL import Image, ImageOps

from docuflow.errors import DocuFlowError

# Tesseract starts one OpenMP thread per core for every page. Documents are already
# processed in parallel by the worker pool, so extra threads only fight over the CPU
# (two scans at once ran several times slower). One thread per Tesseract run is the
# setting its authors recommend for parallel use. An explicit value is kept.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

logger = logging.getLogger(__name__)

MAX_DOCX_UNCOMPRESSED = 100 * 1024 * 1024  # 100 MB
MAX_DOCX_ENTRIES = 5000
MIN_TEXT_LAYER_CHARS = 20  # fewer characters than this on a PDF page means "scanned"
PDF_RENDER_SCALE = 300 / 72  # 300 DPI
LOW_OCR_CONFIDENCE = 60.0


class FileKind(StrEnum):
    PDF = "pdf"
    PNG = "png"
    JPEG = "jpg"
    TIFF = "tiff"
    DOCX = "docx"
    TEXT = "txt"

    @property
    def is_image(self) -> bool:
        return self in {FileKind.PNG, FileKind.JPEG, FileKind.TIFF}

    @property
    def media_type(self) -> str:
        return {
            FileKind.PDF: "application/pdf",
            FileKind.PNG: "image/png",
            FileKind.JPEG: "image/jpeg",
            FileKind.TIFF: "image/tiff",
            FileKind.DOCX: (
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ),
            FileKind.TEXT: "text/plain",
        }[self]


class OcrStatus(StrEnum):
    NOT_NEEDED = "not_needed"  # the document had a text layer
    USED = "used"
    LOW_QUALITY = "low_quality"  # OCR ran but the result looks unreliable
    UNAVAILABLE = "unavailable"  # OCR was needed but Tesseract is not installed/enabled
    FAILED = "failed"


class UnsupportedFileError(DocuFlowError):
    """The file is not an allowed, well-formed document type."""

    status_code = 415


class EmptyDocumentError(DocuFlowError):
    """No readable text could be found in the document."""


@dataclass
class PageText:
    number: int
    text: str
    ocr: bool = False
    ocr_confidence: float | None = None


@dataclass
class ExtractedDocument:
    kind: FileKind
    pages: list[PageText] = field(default_factory=list)
    ocr_status: OcrStatus = OcrStatus.NOT_NEEDED
    page_count: int = 1  # pages in the file (may be more than were read)
    warnings: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(p.text for p in self.pages)

    @property
    def page_texts(self) -> list[str]:
        return [p.text for p in self.pages]

    @property
    def used_ocr(self) -> bool:
        return any(p.ocr for p in self.pages)

    def for_ai(self, max_chars: int) -> str:
        """Text with page markers, so the AI can say where it found each value."""
        parts: list[str] = []
        used = 0
        for page in self.pages:
            chunk = f"[Page {page.number}]\n{page.text.strip()}\n"
            if used + len(chunk) > max_chars:
                parts.append(chunk[: max(0, max_chars - used)])
                break
            parts.append(chunk)
            used += len(chunk)
        return "\n".join(parts)


# ---------------------------------------------------------------------------
# Type detection
# ---------------------------------------------------------------------------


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
        raise UnsupportedFileError("This ZIP file is not a Word document")
    if head and b"\x00" not in head:
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as exc:
            # A multi-byte character may be cut at the 8 KB boundary.
            if exc.start < len(head) - 4:
                raise UnsupportedFileError("Unrecognized file type") from exc
        return FileKind.TEXT
    raise UnsupportedFileError("Unrecognized file type")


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


def check_integrity(path: Path, kind: FileKind) -> None:
    """Quick structural check at upload time, so a broken file is rejected right away."""
    if kind is FileKind.PDF:
        import pypdfium2 as pdfium

        try:
            pdf = pdfium.PdfDocument(str(path))
        except pdfium.PdfiumError as exc:
            if "password" in str(exc).lower():
                raise UnsupportedFileError("Password-protected PDFs are not supported") from exc
            raise UnsupportedFileError("This PDF is damaged or not a valid PDF") from exc
        try:
            if len(pdf) == 0:
                raise UnsupportedFileError("This PDF has no pages")
        finally:
            pdf.close()
    elif kind.is_image:
        try:
            with Image.open(path) as img:
                img.verify()
        except Exception as exc:  # Pillow raises many types for broken images
            raise UnsupportedFileError("This image is damaged or incomplete") from exc


# ---------------------------------------------------------------------------
# OCR
# ---------------------------------------------------------------------------


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None


_ROTATE_RE = re.compile(r"Rotate:\s*(\d+)")


def _upright(image: Image.Image) -> Image.Image:
    """Turn a sideways or upside-down page upright, using Tesseract's orientation check."""
    import pytesseract

    try:
        osd = pytesseract.image_to_osd(image, timeout=30)
    except Exception:  # too little text to tell, or OSD data not installed
        return image
    match = _ROTATE_RE.search(osd)
    rotate = int(match.group(1)) if match else 0
    if rotate in (90, 180, 270):
        logger.debug("Rotating page by %s degrees", rotate)
        # Tesseract reports the clockwise rotation needed; PIL rotates counter-clockwise.
        return image.rotate(-rotate, expand=True)
    return image


def ocr_image(image: Image.Image) -> tuple[str, float | None]:
    """OCR one page image. Returns (text, mean word confidence 0-100)."""
    import pytesseract

    from docuflow.preprocess import prepare_for_ocr

    image = ImageOps.exif_transpose(image).convert("RGB")
    cleaned = prepare_for_ocr(_upright(image))
    data = pytesseract.image_to_data(
        cleaned, output_type=pytesseract.Output.DICT, config="--psm 3", timeout=120
    )
    lines: dict[tuple[int, int, int], list[str]] = {}
    confidences: list[float] = []
    for i, word in enumerate(data["text"]):
        word = (word or "").strip()
        conf = float(data["conf"][i])
        if not word or conf < 0:
            continue
        confidences.append(conf)
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
    text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
    mean = round(sum(confidences) / len(confidences), 1) if confidences else None
    return text, mean


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------


def _finish_ocr(doc: ExtractedDocument, attempted: bool, ocr_possible: bool) -> None:
    ocr_pages = [p for p in doc.pages if p.ocr]
    if ocr_pages:
        confidences = [p.ocr_confidence for p in ocr_pages if p.ocr_confidence is not None]
        low = not confidences or min(confidences) < LOW_OCR_CONFIDENCE
        doc.ocr_status = OcrStatus.LOW_QUALITY if low else OcrStatus.USED
        if low:
            doc.warnings.append("The scan is hard to read, so check the extracted values")
    elif attempted and not ocr_possible:
        doc.ocr_status = OcrStatus.UNAVAILABLE
        doc.warnings.append("This document needs OCR, but OCR is not available")


def _extract_pdf(path: Path, max_pages: int, use_ocr: bool) -> ExtractedDocument:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as exc:
        message = str(exc).lower()
        if "password" in message:
            raise UnsupportedFileError("Password-protected PDFs are not supported") from exc
        raise UnsupportedFileError("This PDF is damaged or not a valid PDF") from exc

    doc = ExtractedDocument(FileKind.PDF)
    needed_ocr = False
    try:
        doc.page_count = len(pdf)
        if doc.page_count == 0:
            raise EmptyDocumentError("The PDF has no pages")
        if doc.page_count > max_pages:
            doc.warnings.append(f"Only the first {max_pages} of {doc.page_count} pages were read")
        for index in range(min(doc.page_count, max_pages)):
            page = pdf[index]
            textpage = page.get_textpage()
            text = textpage.get_text_bounded().replace("\r\n", "\n").replace("\r", "\n")
            textpage.close()
            if len(text.strip()) >= MIN_TEXT_LAYER_CHARS:
                doc.pages.append(PageText(index + 1, text))
            elif use_ocr:
                needed_ocr = True
                bitmap = page.render(scale=PDF_RENDER_SCALE)
                image = bitmap.to_pil()
                try:
                    ocr_text, conf = ocr_image(image)
                finally:
                    image.close()
                    bitmap.close()
                doc.pages.append(PageText(index + 1, ocr_text, ocr=True, ocr_confidence=conf))
            else:
                needed_ocr = True
                doc.pages.append(PageText(index + 1, text))
            page.close()
    finally:
        pdf.close()
    _finish_ocr(doc, needed_ocr, use_ocr)
    return doc


def _extract_image(path: Path, kind: FileKind, max_pages: int, use_ocr: bool) -> ExtractedDocument:
    doc = ExtractedDocument(kind)
    with Image.open(path) as img:
        img.verify()  # detect truncated or corrupt image files early
    with Image.open(path) as img:
        doc.page_count = getattr(img, "n_frames", 1)
        if not use_ocr:
            doc.pages = [PageText(1, "")]
            _finish_ocr(doc, attempted=True, ocr_possible=False)
            return doc
        for index in range(min(doc.page_count, max_pages)):
            img.seek(index)
            text, conf = ocr_image(img.copy())
            doc.pages.append(PageText(index + 1, text, ocr=True, ocr_confidence=conf))
    _finish_ocr(doc, attempted=True, ocr_possible=True)
    return doc


def _extract_docx(path: Path) -> ExtractedDocument:
    import docx

    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return ExtractedDocument(FileKind.DOCX, [PageText(1, "\n".join(parts))])


def extract(path: Path, *, max_pages: int = 50, ocr_enabled: bool = True) -> ExtractedDocument:
    """Extract text page by page. Raises UnsupportedFileError or EmptyDocumentError."""
    kind = detect_kind(path)
    use_ocr = ocr_enabled and ocr_available()

    if kind is FileKind.TEXT:
        text = path.read_text(encoding="utf-8", errors="replace")
        doc = ExtractedDocument(kind, [PageText(1, text)])
    elif kind is FileKind.DOCX:
        doc = _extract_docx(path)
    elif kind.is_image:
        doc = _extract_image(path, kind, max_pages, use_ocr)
    else:
        doc = _extract_pdf(path, max_pages, use_ocr)

    if not doc.text.strip() and doc.ocr_status is not OcrStatus.UNAVAILABLE:
        raise EmptyDocumentError("No readable text was found in this document")
    return doc


def render_preview(path: Path, kind: FileKind, page: int, max_width: int = 1400) -> bytes:
    """Render one page as a PNG for the in-app preview."""
    import io

    if kind is FileKind.PDF:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(str(path))
        try:
            if not 1 <= page <= len(pdf):
                raise IndexError(page)
            pdf_page = pdf[page - 1]
            width = pdf_page.get_width()
            scale = min(max_width / width, 3.0) if width else 2.0
            image = pdf_page.render(scale=scale).to_pil()
            pdf_page.close()
        finally:
            pdf.close()
    elif kind.is_image:
        with Image.open(path) as img:
            frames = getattr(img, "n_frames", 1)
            if not 1 <= page <= frames:
                raise IndexError(page)
            img.seek(page - 1)
            image = ImageOps.exif_transpose(img.copy()).convert("RGB")
        image.thumbnail((max_width, max_width * 2))
    else:
        raise UnsupportedFileError("No visual preview for this file type")

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    image.close()
    return buffer.getvalue()
