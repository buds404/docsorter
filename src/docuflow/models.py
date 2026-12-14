"""Data models shared by the extractors, classifiers and pipeline."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from docuflow.categories import category_keys


class FieldValue(BaseModel):
    """One extracted value, with the evidence behind it."""

    key: str
    value: str | None = None
    found: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    page: int | None = Field(default=None, ge=1)
    source_text: str | None = Field(
        default=None, description="The exact text in the document the value was read from"
    )
    uncertain: bool = False
    note: str | None = None  # why it was flagged, in plain words


class Classification(BaseModel):
    category: str
    confidence: float = Field(ge=0.0, le=1.0)
    fields: dict[str, FieldValue] = Field(default_factory=dict)
    provider: str = "unknown"


# ---------------------------------------------------------------------------
# The structured JSON shape requested from AI models. It is kept flat and generic
# (a list of fields) so that small local models can follow it reliably, and the same
# schema works for every category in the registry.
# ---------------------------------------------------------------------------

CategoryKey = Literal[tuple(category_keys())]  # type: ignore[valid-type]


class AIField(BaseModel):
    model_config = ConfigDict(extra="ignore")

    key: str = Field(max_length=64)
    value: str | None = Field(default=None, max_length=500)
    source_text: str | None = Field(default=None, max_length=500)
    uncertain: bool = False


class AIOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    category: CategoryKey
    confidence: float = Field(ge=0.0, le=1.0)
    fields: list[AIField] = Field(default_factory=list, max_length=40)
