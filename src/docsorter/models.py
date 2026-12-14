"""Data models shared across the pipeline."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class DocType(StrEnum):
    INVOICE = "invoice"
    RECEIPT = "receipt"
    BANK_STATEMENT = "bank_statement"
    CONTRACT = "contract"
    RESUME = "resume"
    ID_DOCUMENT = "id_document"
    UNKNOWN = "unknown"

    @property
    def label(self) -> str:
        return {
            DocType.INVOICE: "Invoice",
            DocType.RECEIPT: "Receipt",
            DocType.BANK_STATEMENT: "BankStatement",
            DocType.CONTRACT: "Contract",
            DocType.RESUME: "Resume",
            DocType.ID_DOCUMENT: "IDDocument",
            DocType.UNKNOWN: "Unknown",
        }[self]

    @property
    def folder(self) -> str:
        return {
            DocType.INVOICE: "Invoices",
            DocType.RECEIPT: "Receipts",
            DocType.BANK_STATEMENT: "Bank_Statements",
            DocType.CONTRACT: "Contracts",
            DocType.RESUME: "Resumes",
            DocType.ID_DOCUMENT: "ID_Documents",
            DocType.UNKNOWN: "Unknown",
        }[self]


class ExtractedFields(BaseModel):
    """Key fields pulled from a document. Every field is optional."""

    date: str | None = Field(default=None, description="Main date as YYYY-MM-DD")
    party: str | None = Field(
        default=None,
        description="Vendor, merchant, bank, counterparty or candidate name",
    )
    amount: float | None = Field(default=None, description="Total amount, if any")
    currency: str | None = Field(default=None, description="ISO currency code, e.g. USD")
    reference: str | None = Field(
        default=None, description="Invoice number, contract title or similar reference"
    )

    @field_validator("currency")
    @classmethod
    def _currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().upper()
        return value if len(value) == 3 and value.isalpha() else None


class Classification(BaseModel):
    doc_type: DocType
    confidence: float = Field(ge=0.0, le=1.0)
    fields: ExtractedFields = Field(default_factory=ExtractedFields)
    provider: str = "unknown"


class AIOutput(BaseModel):
    """Flat schema requested from AI models (simple enough for small local models)."""

    doc_type: DocType
    confidence: float = Field(ge=0.0, le=1.0)
    date: str | None = None
    party: str | None = None
    amount: float | None = None
    currency: str | None = None
    reference: str | None = None

    def to_classification(self, provider: str) -> Classification:
        return Classification(
            doc_type=self.doc_type,
            confidence=self.confidence,
            fields=ExtractedFields(
                date=self.date,
                party=self.party,
                amount=self.amount,
                currency=self.currency,
                reference=self.reference,
            ),
            provider=provider,
        )
