from pathlib import Path

import pytest

from docuflow.extract import (
    EmptyDocumentError,
    FileKind,
    OcrStatus,
    UnsupportedFileError,
    check_integrity,
    detect_kind,
    extract,
    ocr_available,
    render_preview,
)
from docuflow.preprocess import _to_gray, skew_angle
from docuflow.samples import SAMPLES, _render_image, _write_pdf

needs_ocr = pytest.mark.skipif(not ocr_available(), reason="Tesseract is not installed")


def test_type_comes_from_content_not_extension(tmp_path: Path, samples):
    fake = tmp_path / "invoice.pdf"
    fake.write_bytes(b"MZ\x90\x00" + b"\x00" * 64)  # a Windows program named .pdf
    with pytest.raises(UnsupportedFileError):
        detect_kind(fake)
    assert detect_kind(samples["receipt_sunrise_mart.png"]) is FileKind.PNG
    assert detect_kind(samples["expense_report_dec.docx"]) is FileKind.DOCX


def test_digital_pdf_text_and_pages(samples):
    doc = extract(samples["bank_statement_bayview.pdf"])
    assert doc.ocr_status is OcrStatus.NOT_NEEDED
    assert doc.page_count == 2
    assert "Opening Balance" in doc.pages[0].text
    assert "Closing Balance" in doc.pages[1].text
    assert "[Page 2]" in doc.for_ai(10_000)


def test_page_limit_is_respected(tmp_path: Path):
    path = tmp_path / "long.pdf"
    _write_pdf(path, "\f".join(f"Page {i} has enough text to count" for i in range(1, 6)))
    doc = extract(path, max_pages=2)
    assert len(doc.pages) == 2 and doc.page_count == 5
    assert any("first 2 of 5" in w for w in doc.warnings)


def test_corrupted_pdf_is_rejected(tmp_path: Path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4\n garbage without any objects")
    with pytest.raises(UnsupportedFileError, match="damaged"):
        check_integrity(path, FileKind.PDF)


def test_truncated_image_is_rejected(tmp_path: Path, samples):
    data = samples["receipt_sunrise_mart.png"].read_bytes()
    path = tmp_path / "cut.png"
    path.write_bytes(data[: len(data) // 3])
    with pytest.raises(UnsupportedFileError):
        check_integrity(path, FileKind.PNG)


def test_empty_text_file_raises(tmp_path: Path):
    path = tmp_path / "blank.txt"
    path.write_text("   \n  ")
    with pytest.raises(EmptyDocumentError):
        extract(path)


def test_docx_text(samples):
    doc = extract(samples["expense_report_dec.docx"])
    assert "Employee Name: Alex Placeholder" in doc.text


def test_scanned_pdf_without_ocr_is_flagged(samples):
    doc = extract(samples["scanned_invoice_rotated.pdf"], ocr_enabled=False)
    assert doc.ocr_status is OcrStatus.UNAVAILABLE
    assert doc.warnings


@needs_ocr
def test_ocr_reads_noisy_tilted_photo(samples):
    doc = extract(samples["receipt_sunrise_mart.png"])
    assert doc.ocr_status is OcrStatus.USED
    assert "Sunrise Mart" in doc.text
    assert "434.50" in doc.text


@needs_ocr
def test_ocr_turns_sideways_scan_upright(samples):
    doc = extract(samples["scanned_invoice_rotated.pdf"])
    assert doc.used_ocr
    assert "DOS-7781" in doc.text


@pytest.mark.parametrize("tilt", [-6.0, 0.0, 4.0])
def test_skew_is_measured(tilt):
    image = _render_image(SAMPLES["invoice_abc_trading.pdf"], {"skew": tilt})
    assert abs(skew_angle(_to_gray(image)) - tilt) < 0.6


def test_preview_renders_png(samples):
    png = render_preview(samples["bank_statement_bayview.pdf"], FileKind.PDF, 2)
    assert png.startswith(b"\x89PNG")
    with pytest.raises(IndexError):
        render_preview(samples["bank_statement_bayview.pdf"], FileKind.PDF, 3)
