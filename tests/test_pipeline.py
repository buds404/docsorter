import shutil
from pathlib import Path

import pytest

from docsorter.classifiers import ClassifierUnavailable
from docsorter.extract import UnsupportedFileError
from docsorter.models import Classification, DocType
from docsorter.pipeline import FileTooLargeError, Pipeline


def copy(src: Path, tmp_path: Path) -> Path:
    dst = tmp_path / src.name
    shutil.copyfile(src, dst)
    return dst


def test_end_to_end_invoice(pipeline, samples, settings, tmp_path):
    result = pipeline.process(copy(samples["invoice_acme.pdf"], tmp_path))
    doc = result.document
    assert doc["status"] == "organized"
    assert doc["doc_type"] == "invoice"
    assert doc["stored_path"].startswith("Invoices/2026/11/2026-11-28_Invoice_")
    assert (settings.output / doc["stored_path"]).is_file()


def test_keeps_original_by_default(pipeline, samples, tmp_path):
    src = copy(samples["receipt_coffee.pdf"], tmp_path)
    pipeline.process(src)
    assert src.exists()


def test_duplicates_are_skipped(pipeline, samples, tmp_path):
    src = copy(samples["receipt_coffee.pdf"], tmp_path)
    first = pipeline.process(src)
    second = pipeline.process(src)
    assert second.duplicate and second.document["id"] == first.document["id"]
    assert pipeline.db.stats()["total"] == 1


def test_unknown_goes_to_review_and_can_be_approved(pipeline, samples, settings, tmp_path):
    doc = pipeline.process(copy(samples["meeting_notes.txt"], tmp_path)).document
    assert doc["status"] == "needs_review"
    assert doc["stored_path"].startswith("Needs_Review/")

    approved = pipeline.approve(doc["id"], DocType.CONTRACT)
    assert approved["status"] == "organized"
    assert approved["stored_path"].startswith("Contracts/")
    assert (settings.output / approved["stored_path"]).is_file()
    assert not (settings.output / doc["stored_path"]).exists()


def test_id_document_fields_are_minimal(pipeline, samples, tmp_path):
    from docsorter.extract import ocr_available

    if not ocr_available():
        pytest.skip("Tesseract is not installed")
    doc = pipeline.process(copy(samples["passport_scan.png"], tmp_path)).document
    assert doc["doc_type"] == "id_document"
    assert doc["fields"]["party"] is None and doc["fields"]["reference"] is None
    assert "SAMPLE" not in doc["stored_path"]


def test_rejects_unsupported_and_large_files(pipeline, settings, tmp_path):
    exe = tmp_path / "x.pdf"
    exe.write_bytes(b"MZ\x90\x00" + b"\x00" * 64)
    with pytest.raises(UnsupportedFileError):
        pipeline.process(exe)

    big = tmp_path / "big.txt"
    big.write_bytes(b"a" * (settings.max_file_bytes + 1))
    with pytest.raises(FileTooLargeError):
        pipeline.process(big)


def test_corrupt_pdf_is_logged_as_failed(pipeline, tmp_path):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"%PDF-1.7\n this is not really a pdf")
    doc = pipeline.process(bad).document
    assert doc["status"] in {"failed", "needs_review"}


class FakeAI:
    name = "fake"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls = 0

    def classify(self, text: str) -> Classification:
        self.calls += 1
        if self.fail:
            raise ClassifierUnavailable("down")
        return Classification(doc_type=DocType.RESUME, confidence=0.99, provider="fake")


def test_ai_provider_is_used_first(settings, samples, tmp_path):
    ai = FakeAI()
    pipeline = Pipeline(settings, chain=[ai])
    doc = pipeline.process(copy(samples["invoice_acme.pdf"], tmp_path)).document
    assert ai.calls == 1 and doc["provider"] == "fake" and doc["doc_type"] == "resume"


def test_falls_back_to_rules_when_ai_is_down(settings, samples, tmp_path):
    pipeline = Pipeline(settings, chain=[FakeAI(fail=True)])
    doc = pipeline.process(copy(samples["invoice_acme.pdf"], tmp_path)).document
    assert doc["provider"] == "rules" and doc["doc_type"] == "invoice"
