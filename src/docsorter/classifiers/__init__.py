"""Swappable classifier chain. Providers are tried in order. Rules mode always comes last,
so a document is classified even when no AI model is available."""

from __future__ import annotations

import logging
from typing import Protocol

from docsorter.classifiers.ollama import ClassifierUnavailable, OllamaClassifier
from docsorter.classifiers.rules import RulesClassifier
from docsorter.config import Settings
from docsorter.models import Classification

logger = logging.getLogger(__name__)


class Classifier(Protocol):
    name: str

    def classify(self, text: str) -> Classification: ...


def build_chain(settings: Settings) -> list[Classifier]:
    chain: list[Classifier] = []
    for name in settings.provider_list:
        if name == "ollama":
            chain.append(
                OllamaClassifier(
                    settings.ollama_url, settings.ollama_model, settings.ollama_timeout_s
                )
            )
        elif name == "claude":
            key = settings.anthropic_api_key
            if key is None or not key.get_secret_value():
                logger.warning("Claude provider skipped: ANTHROPIC_API_KEY is not set")
                continue
            from docsorter.classifiers.claude import ClaudeClassifier

            try:
                chain.append(
                    ClaudeClassifier(
                        key.get_secret_value(),
                        settings.claude_model,
                        redact_pii=settings.redact_pii,
                    )
                )
            except ClassifierUnavailable as exc:
                logger.warning("Claude provider skipped: %s", exc)
        elif name == "rules":
            chain.append(RulesClassifier())
    return chain


def classify_with_fallback(chain: list[Classifier], text: str) -> Classification:
    for classifier in chain:
        try:
            return classifier.classify(text)
        except ClassifierUnavailable as exc:
            logger.warning("%s unavailable, trying next provider: %s", classifier.name, exc)
    return RulesClassifier().classify(text)


__all__ = ["Classifier", "ClassifierUnavailable", "build_chain", "classify_with_fallback"]
