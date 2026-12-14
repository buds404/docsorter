from datetime import date
from pathlib import Path

import pytest

from docuflow.categories import get_category
from docuflow.naming import (
    InvalidNameError,
    build_filename,
    build_folder,
    clean_user_filename,
    slug,
    validate_folder_template,
)
from docuflow.redact import redact
from docuflow.storage.local import LocalStorage, UnsafePathError

TODAY = date(2026, 12, 14)


@pytest.mark.parametrize(
    ("category", "values", "ext", "expected"),
    [
        (
            "invoice",
            {"vendor_name": "ABC Trading", "invoice_date": "2026-12-14"},
            "PDF",
            "Invoice_ABCTrading_2026-12-14.pdf",
        ),
        (
            "receipt",
            {"merchant_name": "SM Store", "transaction_date": "2026-12-14"},
            "jpg",
            "Receipt_SMStore_2026-12-14.jpg",
        ),
        (
            "bank_statement",
            {"bank_name": "BDO", "period_end": "2026-12-31"},
            "pdf",
            "BankStatement_BDO_2026-12.pdf",
        ),
        (
            "purchase_order",
            {"supplier_name": "XYZ Company Inc.", "po_number": "PO1024"},
            "pdf",
            "PurchaseOrder_XYZCompany_PO1024.pdf",
        ),
    ],
)
def test_names_follow_the_convention(category, values, ext, expected):
    assert build_filename(get_category(category), values, ext, TODAY) == expected


def test_missing_values_fall_back_to_original_name_and_date():
    name = build_filename(get_category("other"), {}, "txt", TODAY, "scan 0042.txt")
    assert name == "Document_Scan0042_2026-12-14.txt"


def test_values_from_documents_cannot_escape():
    values = {"vendor_name": "../../etc/passwd", "invoice_date": "2026-12-14"}
    name = build_filename(get_category("invoice"), values, "pdf/../x", TODAY)
    assert "/" not in name and ".." not in name
    assert slug("Café Ñandú") == "CafeNandu"


def test_user_filename_is_cleaned_and_keeps_real_extension():
    assert clean_user_filename("  My invoice (final).exe ", "pdf") == "My invoice (final).pdf"
    assert clean_user_filename("../../secret/name.pdf", "pdf") == "name.pdf"
    for bad in ("", "...", "CON", "///"):
        with pytest.raises(InvalidNameError):
            clean_user_filename(bad, "pdf")


def test_folders():
    invoice = get_category("invoice")
    assert build_folder(invoice.folder_template, invoice, TODAY) == "Invoices/2026/December"
    assert build_folder(invoice.folder_template, invoice, None) == "Invoices"
    bank = get_category("bank_statement")
    assert build_folder(bank.folder_template, bank, TODAY) == "Bank Statements/2026"
    assert build_folder("{category}/{year}-{month}", bank, TODAY) == "Bank Statements/2026-12"


@pytest.mark.parametrize("bad", ["../x", "a/../../b", "/etc", "a/{secret}", "a/b:c", ""])
def test_unsafe_folder_templates_are_rejected(bad):
    with pytest.raises(InvalidNameError):
        validate_folder_template(bad)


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
    with pytest.raises(UnsafePathError):
        storage.absolute("../../etc/passwd")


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
