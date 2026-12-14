"""Free local AI through Ollama (https://ollama.com). No API key, nothing leaves the machine."""

from __future__ import annotations

import logging

import httpx
from pydantic import ValidationError

from docsorter.classifiers.prompt import SYSTEM_PROMPT, build_user_message
from docsorter.models import AIOutput, Classification

logger = logging.getLogger(__name__)


class ClassifierUnavailable(RuntimeError):
    """The provider cannot be used right now (not running, not configured, bad output)."""


class OllamaClassifier:
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_s: float = 120.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s

    def classify(self, text: str) -> Classification:
        payload = {
            "model": self.model,
            "stream": False,
            # Ollama structured outputs: constrain the reply to our JSON schema.
            "format": AIOutput.model_json_schema(),
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_message(text)},
            ],
        }
        try:
            response = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_s)
            response.raise_for_status()
            content = response.json()["message"]["content"]
            result = AIOutput.model_validate_json(content)
        except httpx.HTTPError as exc:
            raise ClassifierUnavailable(f"Ollama request failed: {type(exc).__name__}") from exc
        except (KeyError, ValueError, ValidationError) as exc:
            raise ClassifierUnavailable("Ollama returned an invalid response") from exc
        return result.to_classification(f"{self.name}:{self.model}")
