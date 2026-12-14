import zipfile
from pathlib import Path

import pytest

from docsorter.extract import FileKind, UnsupportedFileError, detect_kind, extract_text


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("invoice_acme.pdf", FileKind.PDF),
        ("contract_services.docx", FileKind.DOCX),
        ("passport_scan.png", FileKind.PNG),
        ("resume_alex.txt", FileKind.TEXT),
    ],
)
def test_detects_kind_from_content(samples, name, kind):
    assert detect_kind(samples[name]) is kind


def test_extension_is_not_trusted(tmp_path: Path, samples):
    fake = tmp_path / "invoice.pdf"
    fake.write_bytes(b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 100)  # a Windows .exe header
    with pytest.raises(UnsupportedFileError):
        detect_kind(fake)


def test_rejects_plain_zip(tmp_path: Path):
    path = tmp_path / "archive.docx"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("hello.txt", "hi")
    with pytest.raises(UnsupportedFileError):
        detect_kind(path)


def test_rejects_docx_zip_bomb(tmp_path: Path):
    path = tmp_path / "bomb.docx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
        zf.writestr("word/media/huge.bin", b"\x00" * (101 * 1024 * 1024))
    with pytest.raises(UnsupportedFileError, match="unsafe size"):
        detect_kind(path)


def test_extracts_pdf_and_docx_text(samples):
    assert "INV-2026-0142" in extract_text(samples["invoice_acme.pdf"]).text
    assert "SERVICES AGREEMENT" in extract_text(samples["contract_services.docx"]).text


def test_image_without_ocr_returns_empty_text(samples):
    result = extract_text(samples["passport_scan.png"], ocr_enabled=False)
    assert result.text == ""
    assert not result.used_ocr
