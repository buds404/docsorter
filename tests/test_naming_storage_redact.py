from datetime import date
from pathlib import Path

import pytest

from docsorter.models import Classification, DocType, ExtractedFields
from docsorter.naming import build_folder, build_name, slug
from docsorter.redact import redact
from docsorter.storage.local import LocalStorage, UnsafePathError

TODAY = date(2026, 12, 14)


def test_slug_is_filesystem_safe():
    assert slug("Acme Corp. / ../etc") == "AcmeCorpEtc"
    assert slug("Café Ñandú") == "CafeNandu"
    assert slug("../../") == ""


def test_invoice_name_and_folder():
    result = Classification(
        doc_type=DocType.INVOICE,
        confidence=0.9,
        fields=ExtractedFields(
            date="2026-11-28", party="Acme", amount=1250, currency="usd", reference="INV-9"
        ),
    )
    assert build_name(result, "PDF", TODAY) == "2026-11-28_Invoice_Acme_INV9_1250.00USD.pdf"
    assert build_folder(result, TODAY, None) == "Invoices/2026/11"
    assert build_folder(result, TODAY, "Needs_Review") == "Needs_Review"


def test_bad_date_falls_back_to_today():
    result = Classification(
        doc_type=DocType.RESUME, confidence=0.9, fields=ExtractedFields(date="yesterday")
    )
    assert build_name(result, "txt", TODAY) == "2026-12-14_Resume.txt"


def test_storage_never_overwrites(tmp_path: Path):
    storage = LocalStorage(tmp_path / "out")
    src = tmp_path / "a.txt"
    src.write_text("one")
    first = storage.save(src, "X", "doc.txt", move=False)
    src.write_text("two")
    second = storage.save(src, "X", "doc.txt", move=False)
    assert (first, second) == ("X/doc.txt", "X/doc_2.txt")
    assert (tmp_path / "out/X/doc.txt").read_text() == "one"


def test_storage_blocks_path_traversal(tmp_path: Path):
    storage = LocalStorage(tmp_path / "out")
    src = tmp_path / "a.txt"
    src.write_text("x")
    with pytest.raises(UnsafePathError):
        storage.save(src, "../outside", "a.txt", move=False)


def test_redact_masks_pii_but_keeps_dates_and_amounts():
    text = (
        "Email jo@example.com, SSN 123-45-6789, card 4111 1111 1111 1234, "
        "passport X1234567, date 2026-11-28, total 550.00"
    )
    out = redact(text)
    assert "jo@example.com" not in out
    assert "123-45-6789" not in out
    assert "4111 1111 1111 1234" not in out and "[REDACTED-1234]" in out
    assert "X1234567" not in out
    assert "2026-11-28" in out and "550.00" in out
