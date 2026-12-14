import pytest

from docsorter.classifiers.rules import RulesClassifier, find_amount, find_date
from docsorter.models import DocType
from docsorter.samples import SAMPLES

rules = RulesClassifier()


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("invoice_acme.pdf", DocType.INVOICE),
        ("receipt_coffee.pdf", DocType.RECEIPT),
        ("bank_statement_dec.pdf", DocType.BANK_STATEMENT),
        ("contract_services.docx", DocType.CONTRACT),
        ("resume_alex.txt", DocType.RESUME),
        ("passport_scan.png", DocType.ID_DOCUMENT),
        ("meeting_notes.txt", DocType.UNKNOWN),
    ],
)
def test_classifies_sample_types(name, expected):
    assert rules.classify(SAMPLES[name]).doc_type is expected


def test_invoice_fields():
    fields = rules.classify(SAMPLES["invoice_acme.pdf"]).fields
    assert fields.date == "2026-11-28"
    assert fields.party == "ACME Office Supplies Ltd."
    assert fields.amount == 550.0
    assert fields.currency == "USD"
    assert fields.reference == "INV-2026-0142"


def test_bank_statement_uses_period_end_and_closing_balance():
    fields = rules.classify(SAMPLES["bank_statement_dec.pdf"]).fields
    assert fields.date == "2026-11-30"
    assert fields.amount == 3735.25


def test_contract_party():
    assert rules.classify(SAMPLES["contract_services.docx"]).fields.party == "Example Studio LLC"


def test_id_document_keeps_only_expiry_date():
    fields = rules.classify(SAMPLES["passport_scan.png"]).fields
    assert fields.date == "2032-03-04"  # expiry, never the date of birth
    assert fields.party is None
    assert fields.reference is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Date: 2026-02-03", "2026-02-03"),
        ("Dated March 5, 2026", "2026-03-05"),
        ("on 7 Aug 2025", "2025-08-07"),
        ("12/31/2026", "2026-12-31"),
        ("31/12/2026", "2026-12-31"),
        ("2026-02-30 is not real", None),
        ("no date here", None),
    ],
)
def test_find_date(text, expected):
    assert find_date(text) == expected


def test_grand_total_beats_subtotal():
    assert find_amount("Subtotal: 100.00\nTotal: 110.00 EUR") == (110.0, "EUR")
    assert find_amount("Grand Total: £1,250.00") == (1250.0, "GBP")
