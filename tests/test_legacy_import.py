"""Import of the DocSorter v1 history."""

import json
import sqlite3

from docuflow.db import Document, DocumentStatus
from docuflow.db.legacy import import_v1


def make_v1(data_dir, samples):  # type: ignore[no-untyped-def]
    organized = data_dir / "organized"
    (organized / "Needs_Review").mkdir(parents=True)
    (organized / "Needs_Review" / "x.pdf").write_bytes(
        samples["invoice_abc_trading.pdf"].read_bytes()
    )
    db = data_dir / "docsorter.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE documents (id INTEGER PRIMARY KEY, sha256 TEXT, original_name TEXT, "
        "stored_path TEXT, file_kind TEXT, doc_type TEXT, confidence REAL, provider TEXT, "
        "fields_json TEXT, status TEXT, used_ocr INTEGER, error TEXT, created_at TEXT, "
        "updated_at TEXT)"
    )
    rows = [
        ("a" * 64, "acme.pdf", "Receipts/2026/12/r.pdf", "pdf", "receipt", 0.9, "rules",
         json.dumps({"date": "2026-12-03", "party": "Bean There", "amount": 7.75,
                     "currency": "USD"}), "organized"),
        ("b" * 64, "x.pdf", "Needs_Review/x.pdf", "pdf", "unknown", 0.2, "rules", "{}",
         "needs_review"),
        ("c" * 64, "cv.txt", "Resumes/cv.txt", "txt", "resume", 0.9, "rules", "{}", "organized"),
        ("d" * 64, "evil.pdf", "../../etc/passwd", "pdf", "unknown", 0.1, "rules", "{}",
         "needs_review"),
    ]  # fmt: skip
    conn.executemany(
        "INSERT INTO documents (sha256, original_name, stored_path, file_kind, doc_type, "
        "confidence, provider, fields_json, status, used_ocr, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '2026-12-01', '2026-12-01')",
        rows,
    )
    conn.commit()
    conn.close()
    return db


def test_v1_history_is_imported_once_and_read_only(pipeline, settings, samples):
    db = make_v1(settings.data_dir, samples)
    before = db.read_bytes()
    assert import_v1(pipeline, db) == 3  # the path-traversal row is skipped
    assert import_v1(pipeline, db) == 0  # only once
    assert db.read_bytes() == before
    assert (settings.data_dir / "organized/Needs_Review/x.pdf").is_file()  # copied, not moved

    with pipeline.db.session() as session:
        docs = {d.original_name: d for d in session.query(Document)}
        receipt = docs["acme.pdf"]
        assert receipt.status == DocumentStatus.APPROVED and receipt.category == "receipt"
        values = {f.key: f.value for f in receipt.fields}
        assert values["merchant_name"] == "Bean There" and values["total_amount"] == "7.75"
        assert docs["cv.txt"].category == "other"
        assert docs["x.pdf"].status == DocumentStatus.QUEUED
    pipeline.process(docs["x.pdf"].id)
    with pipeline.db.session() as session:
        assert session.get(Document, docs["x.pdf"].id).category == "invoice"
