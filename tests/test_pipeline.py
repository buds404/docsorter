"""The full workflow: upload validation, duplicates, processing, review, approval,
folder organization, error handling and the database records behind it."""

from pathlib import Path

import pytest
from conftest import process
from sqlalchemy import select

from docuflow.classifiers.base import ClassifierUnavailable
from docuflow.config import Settings
from docuflow.db import Document, DocumentStatus, ProcessingEvent
from docuflow.errors import (
    DuplicateFileError,
    FieldValidationError,
    FileTooLargeError,
    InvalidStateError,
)
from docuflow.extract import UnsupportedFileError
from docuflow.pipeline import Pipeline
from docuflow.queries import DocumentQuery, list_documents, stats


def get(pipeline: Pipeline, doc_id: int) -> Document:
    with pipeline.db.session() as session:
        doc = session.get(Document, doc_id)
        assert doc is not None
        _ = doc.fields, doc.events  # load before the session closes
        return doc


# ---------------------------------------------------------------- upload


def test_upload_keeps_the_original_untouched(pipeline, copy_of):
    original = copy_of("invoice_abc_trading.pdf")
    before = original.read_bytes()
    doc_id = process(pipeline, original)
    assert original.read_bytes() == before  # not renamed, moved or changed
    doc = get(pipeline, doc_id)
    assert doc.status == DocumentStatus.NEEDS_REVIEW  # never filed without a review
    assert doc.final_path is None
    staged = pipeline.staging.absolute(doc.staged_path)
    assert staged.read_bytes() == before and staged.name != original.name


def test_too_large_and_empty_files_are_rejected(settings, tmp_path, copy_of):
    pipeline = Pipeline(settings.model_copy(update={"max_file_mb": 1}))
    big = tmp_path / "big.txt"
    big.write_text("x" * (1024 * 1024 + 1))
    with pytest.raises(FileTooLargeError):
        pipeline.ingest(big)
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    with pytest.raises(UnsupportedFileError, match="empty"):
        pipeline.ingest(empty)


def test_disguised_and_corrupt_files_are_rejected(pipeline, tmp_path):
    exe = tmp_path / "invoice.pdf"
    exe.write_bytes(b"MZ\x90\x00" + b"\x00" * 64)
    with pytest.raises(UnsupportedFileError):
        pipeline.ingest(exe)
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4 not really a pdf")
    with pytest.raises(UnsupportedFileError, match="damaged"):
        pipeline.ingest(broken)
    with pipeline.db.session() as session:
        assert session.scalar(select(Document.id)) is None  # nothing was stored


def test_duplicates_are_detected_by_content(pipeline, copy_of, tmp_path):
    first = process(pipeline, copy_of("invoice_abc_trading.pdf"))
    renamed = tmp_path / "copy with another name.pdf"
    renamed.write_bytes(copy_of("invoice_abc_trading.pdf").read_bytes())
    with pytest.raises(DuplicateFileError) as info:
        pipeline.ingest(renamed)
    assert info.value.existing_id == first


def test_rejected_document_can_be_uploaded_again(pipeline, copy_of):
    doc_id = process(pipeline, copy_of("receipt_sunrise_mart.png"))
    pipeline.reject(doc_id, "Wrong client")
    assert get(pipeline, doc_id).staged_path is None
    again = pipeline.ingest(copy_of("receipt_sunrise_mart.png"))
    assert again.requeued and again.document_id == doc_id
    pipeline.process(doc_id)
    assert get(pipeline, doc_id).status == DocumentStatus.NEEDS_REVIEW


# ------------------------------------------------------- review and filing


def test_approve_files_with_standard_name_and_folder(pipeline, copy_of, settings):
    doc_id = process(pipeline, copy_of("invoice_abc_trading.pdf"))
    doc = get(pipeline, doc_id)
    assert doc.proposed_filename == "Invoice_ABCTrading_2026-11-28.pdf"
    assert doc.proposed_folder == "Invoices/2026/November"
    pipeline.approve(doc_id)
    doc = get(pipeline, doc_id)
    assert doc.status == DocumentStatus.APPROVED
    assert doc.final_path == "Invoices/2026/November/Invoice_ABCTrading_2026-11-28.pdf"
    assert (settings.output / doc.final_path).is_file()
    assert doc.staged_path is None
    assert [e.kind for e in doc.events] == ["uploaded", "classified", "approved"]


def test_same_name_is_never_overwritten(pipeline, tmp_path):
    from docuflow.samples import _write_pdf

    paths = []
    for n in (1, 2):
        path = tmp_path / f"inv{n}.pdf"
        _write_pdf(path, f"ABC Trading Co.\nINVOICE\nInvoice No: {n}\nInvoice Date: 2026-11-28")
        paths.append(path)
    ids = [process(pipeline, p) for p in paths]
    for doc_id in ids:
        pipeline.approve(doc_id)
    finals = sorted(Path(get(pipeline, i).final_path).name for i in ids)
    assert finals == ["Invoice_ABCTrading_2026-11-28.pdf", "Invoice_ABCTrading_2026-11-28_2.pdf"]


def test_reviewer_corrections(pipeline, copy_of):
    doc_id = process(pipeline, copy_of("invoice_abc_trading.pdf"))
    pipeline.update(
        doc_id, fields={"vendor_name": "ABC Trading Corporation", "due_date": "Jan 15, 2027"}
    )
    doc = get(pipeline, doc_id)
    fields = {f.key: f for f in doc.fields}
    assert fields["due_date"].value == "2027-01-15"  # normalized
    assert fields["due_date"].edited and fields["due_date"].original_value == "2026-12-28"
    assert doc.proposed_filename == "Invoice_ABCTrading_2026-11-28.pdf"  # "Corporation" dropped

    pipeline.update(doc_id, filename="Client X - November.pdf")
    assert get(pipeline, doc_id).proposed_filename == "Client X - November.pdf"
    pipeline.update(doc_id, fields={"vendor_name": "Other Vendor"})
    assert get(pipeline, doc_id).proposed_filename == "Client X - November.pdf"  # kept
    pipeline.update(doc_id, filename="")
    assert get(pipeline, doc_id).proposed_filename == "Invoice_OtherVendor_2026-11-28.pdf"

    with pytest.raises(FieldValidationError) as info:
        pipeline.update(doc_id, fields={"invoice_date": "someday", "po_number": "1"})
    assert set(info.value.errors) == {"invoice_date", "po_number"}


def test_changing_category_keeps_shared_values(pipeline, copy_of):
    doc_id = process(pipeline, copy_of("invoice_abc_trading.pdf"))
    pipeline.update(doc_id, category="purchase_order")
    doc = get(pipeline, doc_id)
    fields = {f.key: f.value for f in doc.fields}
    assert doc.category == "purchase_order"
    assert set(fields) == {"supplier_name", "po_number", "order_date", "total_amount", "currency"}
    assert fields["total_amount"] == "560.00"
    assert doc.proposed_folder.startswith("Purchase Orders")


def test_only_reviewable_documents_change(pipeline, copy_of):
    doc_id = process(pipeline, copy_of("invoice_abc_trading.pdf"))
    pipeline.approve(doc_id)
    with pytest.raises(InvalidStateError):
        pipeline.update(doc_id, fields={"vendor_name": "x"})
    with pytest.raises(InvalidStateError):
        pipeline.approve(doc_id)
    with pytest.raises(InvalidStateError):
        pipeline.reject(doc_id)


# ------------------------------------------------------- reliability


def test_unreadable_document_fails_without_stopping_the_batch(pipeline, tmp_path, copy_of):
    blank = tmp_path / "blank.txt"
    blank.write_text("    \n   ")
    bad = process(pipeline, blank)
    good = process(pipeline, copy_of("purchase_order_xyz.pdf"))
    assert get(pipeline, bad).status == DocumentStatus.FAILED
    assert "No readable text" in get(pipeline, bad).error
    assert get(pipeline, good).status == DocumentStatus.NEEDS_REVIEW


def test_failed_document_can_be_retried(pipeline, tmp_path):
    path = tmp_path / "later.txt"
    path.write_text("   ")
    doc_id = process(pipeline, path)
    staged = pipeline.staging.absolute(get(pipeline, doc_id).staged_path)
    staged.write_text("INVOICE\nInvoice No: 77\nTotal Due: 5.00 USD")  # e.g. OCR now installed
    pipeline.retry(doc_id)
    pipeline.process(doc_id)
    assert get(pipeline, doc_id).category == "invoice"


class Broken:
    name = "broken"

    def classify(self, text):  # type: ignore[no-untyped-def]
        raise ClassifierUnavailable("AI is down")


class Crashing:
    name = "crashing"

    def classify(self, text):  # type: ignore[no-untyped-def]
        raise RuntimeError("unexpected")


def test_ai_errors_fall_back_to_rules(settings, copy_of):
    pipeline = Pipeline(settings, chain=[Broken(), Crashing()])
    doc = get(pipeline, process(pipeline, copy_of("purchase_order_xyz.pdf")))
    assert doc.category == "purchase_order" and doc.provider == "rules"


def test_auto_approve_only_files_confident_results(settings, copy_of):
    pipeline = Pipeline(settings.model_copy(update={"auto_approve": True}))
    confident = get(pipeline, process(pipeline, copy_of("purchase_order_xyz.pdf")))
    unsure = get(pipeline, process(pipeline, copy_of("meeting_notes.txt")))
    assert confident.status == DocumentStatus.APPROVED and confident.auto_approved
    assert unsure.status == DocumentStatus.NEEDS_REVIEW and unsure.low_confidence


def test_stuck_documents_are_resumed(pipeline, copy_of):
    doc_id = pipeline.ingest(copy_of("invoice_abc_trading.pdf")).document_id
    assert pipeline.pending_ids() == [doc_id]
    pipeline.process(doc_id)
    pipeline.process(doc_id)  # a second call is a no-op, never processes twice
    with pipeline.db.session() as session:
        kinds = session.scalars(
            select(ProcessingEvent.kind).where(ProcessingEvent.document_id == doc_id)
        )
        assert list(kinds).count("classified") == 1


# ------------------------------------------------------- database queries


def test_search_filter_sort_and_stats(pipeline, samples, copy_of):
    ids = {name: process(pipeline, copy_of(name)) for name in samples}
    pipeline.approve(ids["purchase_order_xyz.pdf"])
    pipeline.reject(ids["meeting_notes.txt"])
    with pipeline.db.session() as session:
        found, total = list_documents(session, DocumentQuery(q="po1024"))
        assert total == 1 and found[0].id == ids["purchase_order_xyz.pdf"]
        found, _ = list_documents(session, DocumentQuery(q="client payment"))  # page text
        assert [d.id for d in found] == [ids["bank_statement_bayview.pdf"]]
        found, total = list_documents(session, DocumentQuery(category="invoice"))
        assert total == 2
        found, _ = list_documents(
            session, DocumentQuery(statuses=["needs_review"], sort="total_amount", order="desc")
        )
        amounts = [d.total_amount for d in found if d.total_amount is not None]
        assert amounts == sorted(amounts, reverse=True)
        found, total = list_documents(session, DocumentQuery(q="100%_\\"))  # wildcards escaped
        assert total == 0
        numbers = stats(session)
    assert numbers["total"] == 7
    assert numbers["approved"] == 1 and numbers["rejected"] == 1
    assert numbers["needs_review"] == 5
    invoices = next(c for c in numbers["by_category"] if c["key"] == "invoice")
    assert invoices["total"] == 2


def test_postgres_ready_schema_uses_portable_types():
    from docuflow.db import Base

    for table in Base.metadata.tables.values():
        for column in table.columns:
            assert column.type.__class__.__name__ in {
                "Integer", "String", "Text", "Boolean", "Float", "Numeric", "Date",
                "DateTime", "JSON",
            }, (table.name, column.name)  # fmt: skip


def test_database_url_setting(tmp_path):
    settings = Settings(data_dir=tmp_path, _env_file=None)
    assert settings.db_url == f"sqlite:///{(tmp_path / 'docuflow.db').resolve()}"
    custom = Settings(data_dir=tmp_path, database_url="postgresql+psycopg://u@h/db", _env_file=None)
    assert custom.db_url.startswith("postgresql")
