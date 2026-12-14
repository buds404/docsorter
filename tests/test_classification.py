"""Document classification and metadata extraction (rules mode, AI output handling and
validation of AI results)."""

import pytest

from docuflow.categories import CATEGORIES, get_category
from docuflow.classifiers.base import from_ai_output
from docuflow.classifiers.prompt import SYSTEM_PROMPT
from docuflow.classifiers.rules import RulesClassifier
from docuflow.extract import extract
from docuflow.models import AIOutput, Classification, FieldValue
from docuflow.parsing import parse_currency, parse_date, parse_money
from docuflow.validation import validate

EXPECTED = {
    "invoice_abc_trading.pdf": (
        "invoice",
        {
            "vendor_name": "ABC Trading Co.",
            "invoice_number": "INV-2026-0142",
            "invoice_date": "2026-11-28",
            "due_date": "2026-12-28",
            "total_amount": "560.00",
            "currency": "PHP",
        },
    ),
    "bank_statement_bayview.pdf": (
        "bank_statement",
        {
            "bank_name": "Bayview Savings Bank",
            "account_holder": "Jordan Sample",
            "period_start": "2026-11-01",
            "period_end": "2026-11-30",
            "opening_balance": "241055.00",
            "closing_balance": "373525.00",
            "currency": "PHP",
        },
    ),
    "purchase_order_xyz.pdf": (
        "purchase_order",
        {
            "supplier_name": "XYZ Company Inc.",
            "po_number": "PO1024",
            "order_date": "2026-12-02",
            "total_amount": "25500.00",
            "currency": "PHP",
        },
    ),
    "expense_report_dec.docx": (
        "expense_report",
        {
            "employee_name": "Alex Placeholder",
            "report_date": "2026-12-10",
            "expense_category": "Travel",
            "total_amount": "12750.00",
            "currency": "PHP",
        },
    ),
}


def _run(path):  # type: ignore[no-untyped-def]
    doc = extract(path)
    return validate(RulesClassifier().classify(doc.text), doc.page_texts)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_rules_classify_and_extract(samples, name):
    category, fields = EXPECTED[name]
    result = _run(samples[name])
    assert result.category == category
    assert result.confidence >= 0.8
    for key, value in fields.items():
        assert result.fields[key].value == value, key
        assert not result.fields[key].uncertain, key


def test_page_reference_points_to_the_right_page(samples):
    result = _run(samples["bank_statement_bayview.pdf"])
    assert result.fields["opening_balance"].page == 1
    assert result.fields["closing_balance"].page == 2
    assert "Closing Balance" in (result.fields["closing_balance"].source_text or "")


def test_unrelated_text_is_other_with_low_confidence(samples):
    result = _run(samples["meeting_notes.txt"])
    assert result.category == "other"
    assert result.confidence < 0.5


def test_every_expected_field_is_listed_even_when_missing():
    result = validate(RulesClassifier().classify("INVOICE\nTotal Due: $10.00"), ["x"])
    assert set(result.fields) == set(get_category("invoice").field_keys)
    assert result.fields["due_date"].found is False
    assert result.fields["due_date"].value is None


def _ai(category: str, **fields: tuple[str | None, str | None]) -> Classification:
    output = AIOutput(
        category=category,
        confidence=0.9,
        fields=[{"key": k, "value": v, "source_text": s} for k, (v, s) in fields.items()],
    )
    return from_ai_output(output, "test")


def test_invented_values_are_flagged_not_trusted():
    page = "ACME Supplies\nInvoice No: A-1\nTotal Due: 100.00 USD"
    result = validate(
        _ai(
            "invoice",
            vendor_name=("ACME Supplies", "ACME Supplies"),
            invoice_number=("A-1", "Invoice No: A-1"),
            due_date=("2026-01-31", "Due: 31 Jan 2026"),  # not in the document
            total_amount=("999.00", "Total Due: 100.00 USD"),  # does not match its source
        ),
        [page],
    )
    assert not result.fields["vendor_name"].uncertain
    assert result.fields["invoice_number"].page == 1
    assert result.fields["due_date"].uncertain
    assert result.fields["total_amount"].uncertain
    assert result.fields["total_amount"].confidence <= 0.4


def test_ai_values_are_normalized():
    page = "Invoice Date: 28 November 2026\nTotal: $1,250.50"
    result = validate(
        _ai(
            "invoice",
            invoice_date=("28 November 2026", "Invoice Date: 28 November 2026"),
            total_amount=("$1,250.50", "Total: $1,250.50"),
            currency=("$", "Total: $1,250.50"),
        ),
        [page],
    )
    assert result.fields["invoice_date"].value == "2026-11-28"
    assert result.fields["total_amount"].value == "1250.50"
    assert result.fields["currency"].value == "USD"
    assert not any(f.uncertain for f in result.fields.values() if f.found)


def test_ai_output_drops_fields_of_other_categories():
    result = _ai("receipt", merchant_name=("Shop", None), po_number=("PO1", None))
    assert "po_number" not in result.fields
    assert result.fields["merchant_name"].value == "Shop"


def test_unknown_category_from_ai_is_rejected():
    with pytest.raises(ValueError):
        AIOutput(category="passport", confidence=0.9)


def test_prompt_covers_every_category_and_field():
    for category in CATEGORIES:
        assert f"- {category.key}:" in SYSTEM_PROMPT
        for spec in category.fields:
            assert spec.key in SYSTEM_PROMPT
    assert "Never invent" in SYSTEM_PROMPT


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12-14", "2026-12-14"),
        ("December 14, 2026", "2026-12-14"),
        ("14 Dec 2026", "2026-12-14"),
        ("12/14/2026", "2026-12-14"),
        ("31/12/2026", "2026-12-31"),
        ("not a date", None),
    ],
)
def test_parse_date(raw, expected):
    parsed = parse_date(raw)
    assert (parsed.isoformat() if parsed else None) == expected


def test_parse_money_and_currency():
    assert str(parse_money("PHP 25,500.00")) == "25500.00"
    assert str(parse_money("(1,000.00)")) == "-1000.00"
    assert parse_money("n/a") is None
    assert parse_currency("Total P 434.50") == "PHP"
    assert parse_currency("€ 10") == "EUR"
    assert parse_currency("Total 10.00") is None


def test_field_value_model_limits():
    with pytest.raises(ValueError):
        FieldValue(key="x", confidence=1.5)


def test_rules_ignore_page_markers_added_for_ai(samples):
    doc = extract(samples["meeting_notes.txt"])
    result = validate(RulesClassifier().classify(doc.for_ai(5000)), doc.page_texts)
    assert result.fields["title"].value == "Team sync notes"
    assert not result.fields["title"].uncertain
