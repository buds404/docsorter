"""Shared types for classifier providers."""

from __future__ import annotations

from typing import Protocol

from docuflow.categories import get_category
from docuflow.models import AIOutput, Classification, FieldValue


class ClassifierUnavailable(RuntimeError):
    """The provider cannot be used right now (not running, not configured, bad output)."""


class Classifier(Protocol):
    name: str

    def classify(self, text: str) -> Classification: ...


def from_ai_output(output: AIOutput, provider: str) -> Classification:
    """Turn the model's JSON into a Classification. Unknown field keys are dropped."""
    category = get_category(output.category)
    allowed = set(category.field_keys)
    fields: dict[str, FieldValue] = {}
    for item in output.fields:
        if item.key not in allowed or item.key in fields:
            continue
        fields[item.key] = FieldValue(
            key=item.key,
            value=item.value,
            found=item.value is not None,
            source_text=item.source_text,
            uncertain=item.uncertain,
            confidence=output.confidence,
        )
    return Classification(
        category=category.key, confidence=output.confidence, fields=fields, provider=provider
    )
