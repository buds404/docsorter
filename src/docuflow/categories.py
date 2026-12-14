"""The document category registry.

Every category is described once, here: its display name, the fields to extract, how
approved files are named, and where they are filed. The classifiers, the validation step,
the naming rules, the API and the web app all read from this registry, so adding a new
category (or a new industry) means adding one entry below.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class FieldKind(StrEnum):
    TEXT = "text"
    DATE = "date"  # stored as YYYY-MM-DD
    MONEY = "money"  # stored as a plain decimal string, e.g. "1250.00"
    CURRENCY = "currency"  # ISO 4217 code, e.g. "USD"


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    kind: FieldKind = FieldKind.TEXT
    description: str = ""
    # Labels that commonly introduce this value in a document ("Invoice No:", ...).
    # Used by the offline rules extractor.
    hints: tuple[str, ...] = ()
    # Personal data that must never leave the machine (masked before any cloud AI call).
    sensitive: bool = False


@dataclass(frozen=True)
class Category:
    key: str
    label: str  # "Bank Statement"
    plural: str  # "Bank Statements" (default folder name)
    file_prefix: str  # "BankStatement"
    description: str
    fields: tuple[FieldSpec, ...] = ()
    # Filename parts after the prefix, e.g. ("vendor_name", "invoice_date").
    # A part is a field key; "{yyyy_mm:field}" formats a date field as 2026-12.
    name_parts: tuple[str, ...] = ()
    # The field that decides which year/month folder a document is filed under.
    date_field: str | None = None
    # Default folder template. Placeholders: {year}, {month} (01-12), {month_name}.
    folder_template: str = ""
    keywords: tuple[tuple[str, float], ...] = field(default_factory=tuple)

    def field(self, key: str) -> FieldSpec | None:
        return next((f for f in self.fields if f.key == key), None)

    @property
    def field_keys(self) -> tuple[str, ...]:
        return tuple(f.key for f in self.fields)


def _money(key: str, label: str, *hints: str) -> FieldSpec:
    return FieldSpec(key, label, FieldKind.MONEY, hints=hints)


CURRENCY = FieldSpec(
    "currency", "Currency", FieldKind.CURRENCY, "Three-letter ISO code such as USD or PHP"
)
TOTAL_HINTS = ("grand total", "total due", "amount due", "balance due", "total amount", "total")

CATEGORIES: tuple[Category, ...] = (
    Category(
        key="invoice",
        label="Invoice",
        plural="Invoices",
        file_prefix="Invoice",
        description="A bill from a vendor requesting payment for goods or services.",
        fields=(
            FieldSpec("vendor_name", "Vendor", hints=("vendor", "from", "seller", "issued by")),
            FieldSpec(
                "invoice_number",
                "Invoice number",
                hints=("invoice number", "invoice no", "invoice #", "invoice id"),
            ),
            FieldSpec(
                "invoice_date", "Invoice date", FieldKind.DATE, hints=("invoice date", "date")
            ),
            FieldSpec("due_date", "Due date", FieldKind.DATE, hints=("due date", "payment due")),
            _money("total_amount", "Total amount", *TOTAL_HINTS),
            CURRENCY,
        ),
        name_parts=("vendor_name", "invoice_date"),
        date_field="invoice_date",
        folder_template="Invoices/{year}/{month_name}",
        keywords=(
            (r"\binvoice\b", 3.0),
            (r"\binvoice\s*(no|number|#|id)", 3.0),
            (r"\bbill\s+to\b", 2.0),
            (r"\bdue\s+date\b", 1.5),
            (r"\bpayment\s+terms\b", 1.5),
            (r"\bsubtotal\b", 1.0),
            (r"\b(vat|tax)\b", 0.5),
        ),
    ),
    Category(
        key="receipt",
        label="Receipt",
        plural="Receipts",
        file_prefix="Receipt",
        description="Proof that a payment was already made, from a shop, restaurant or service.",
        fields=(
            FieldSpec("merchant_name", "Merchant", hints=("merchant", "sold by")),
            FieldSpec(
                "transaction_date",
                "Transaction date",
                FieldKind.DATE,
                hints=("transaction date", "date"),
            ),
            FieldSpec(
                "receipt_number",
                "Receipt number",
                hints=("receipt number", "receipt no", "receipt #", "transaction id", "or no"),
            ),
            _money("total_amount", "Total amount", *TOTAL_HINTS),
            CURRENCY,
        ),
        name_parts=("merchant_name", "transaction_date"),
        date_field="transaction_date",
        folder_template="Receipts/{year}/{month_name}",
        keywords=(
            (r"\breceipt\b", 3.0),
            (r"\bthank\s+you\s+for\s+(your\s+)?(purchase|shopping|visit)", 2.5),
            (r"\b(cash|change)\s*(tendered)?\b", 0.8),
            (r"\b(visa|mastercard|amex|debit|gcash)\b", 1.0),
            (r"\bcashier\b", 1.5),
            (r"\b(store|register)\s*#?\d*", 0.8),
        ),
    ),
    Category(
        key="bank_statement",
        label="Bank Statement",
        plural="Bank Statements",
        file_prefix="BankStatement",
        description="A bank's summary of account activity over a period.",
        fields=(
            FieldSpec("bank_name", "Bank", hints=("bank",)),
            FieldSpec(
                "account_holder",
                "Account holder",
                hints=("account holder", "account name", "customer name"),
                sensitive=True,
            ),
            FieldSpec("period_start", "Period start", FieldKind.DATE),
            FieldSpec("period_end", "Period end", FieldKind.DATE),
            _money("opening_balance", "Opening balance", "opening balance", "beginning balance"),
            _money("closing_balance", "Closing balance", "closing balance", "ending balance"),
            CURRENCY,
        ),
        name_parts=("bank_name", "{yyyy_mm:period_end}"),
        date_field="period_end",
        folder_template="Bank Statements/{year}",
        keywords=(
            (r"\b(bank|account)\s+statement\b", 4.0),
            (r"\bstatement\s+period\b", 3.0),
            (r"\b(opening|closing|beginning|ending)\s+balance\b", 3.0),
            (r"\baccount\s+(number|no)\b", 1.5),
            (r"\b(withdrawals?|deposits?)\b", 1.0),
        ),
    ),
    Category(
        key="purchase_order",
        label="Purchase Order",
        plural="Purchase Orders",
        file_prefix="PurchaseOrder",
        description="An order a business sends to a supplier for goods or services.",
        fields=(
            FieldSpec("supplier_name", "Supplier", hints=("supplier", "vendor", "to")),
            FieldSpec(
                "po_number",
                "PO number",
                hints=("purchase order number", "purchase order no", "po number", "po no", "po #"),
            ),
            FieldSpec(
                "order_date", "Order date", FieldKind.DATE, hints=("order date", "po date", "date")
            ),
            _money("total_amount", "Total amount", *TOTAL_HINTS),
            CURRENCY,
        ),
        name_parts=("supplier_name", "po_number"),
        date_field="order_date",
        folder_template="Purchase Orders/{year}",
        keywords=(
            (r"\bpurchase\s+order\b", 4.0),
            (r"\bp\.?o\.?\s*(no|number|#)", 3.0),
            (r"\bsupplier\b", 1.5),
            (r"\bship\s+to\b", 1.5),
            (r"\b(delivery|ship)\s+date\b", 1.0),
            (r"\bauthori[sz]ed\s+by\b", 1.0),
        ),
    ),
    Category(
        key="expense_report",
        label="Expense Report",
        plural="Expense Reports",
        file_prefix="ExpenseReport",
        description="An employee's claim for reimbursement of business expenses.",
        fields=(
            FieldSpec(
                "employee_name",
                "Employee",
                hints=("employee name", "employee", "submitted by", "claimant"),
                sensitive=True,
            ),
            FieldSpec(
                "report_date",
                "Report date",
                FieldKind.DATE,
                hints=("report date", "date submitted", "submission date", "date"),
            ),
            FieldSpec(
                "expense_category",
                "Expense category",
                hints=("expense category", "category", "purpose"),
            ),
            _money(
                "total_amount", "Total amount", "total reimbursement", "total claimed", *TOTAL_HINTS
            ),
            CURRENCY,
        ),
        name_parts=("employee_name", "report_date"),
        date_field="report_date",
        folder_template="Expense Reports/{year}",
        keywords=(
            (r"\bexpense\s+(report|claim)\b", 4.0),
            (r"\breimburse(ment|able)?\b", 2.5),
            (r"\bemployee\b", 1.5),
            (r"\b(mileage|per\s+diem|travel|meals)\b", 1.0),
            (r"\bapproved\s+by\b", 0.8),
        ),
    ),
    Category(
        key="other",
        label="Other",
        plural="Other",
        file_prefix="Document",
        description="Anything that is not one of the categories above, or is unclear.",
        fields=(
            FieldSpec("title", "Title or subject"),
            FieldSpec("party_name", "Company or person"),
            FieldSpec("document_date", "Document date", FieldKind.DATE, hints=("date",)),
        ),
        name_parts=("party_name", "document_date"),
        date_field="document_date",
        folder_template="Other",
    ),
)

OTHER = "other"
_BY_KEY = {c.key: c for c in CATEGORIES}

# Categories from DocSorter v1 that are no longer separate types.
LEGACY_CATEGORY_MAP = {
    "invoice": "invoice",
    "receipt": "receipt",
    "bank_statement": "bank_statement",
    "contract": OTHER,
    "resume": OTHER,
    "id_document": OTHER,
    "unknown": OTHER,
}


def get_category(key: str | None) -> Category:
    """Return the category, or Other for anything unknown."""
    return _BY_KEY.get(key or "", _BY_KEY[OTHER])


def is_category(key: str | None) -> bool:
    return key in _BY_KEY


def category_keys() -> list[str]:
    return [c.key for c in CATEGORIES]
