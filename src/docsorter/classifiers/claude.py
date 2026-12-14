"""Optional cloud AI through the Claude API. Only used if it is listed in
DOCSORTER_PROVIDERS and ANTHROPIC_API_KEY is set. Requires `pip install .[claude]`."""

from __future__ import annotations

from docsorter.classifiers.ollama import ClassifierUnavailable
from docsorter.classifiers.prompt import SYSTEM_PROMPT, build_user_message
from docsorter.models import AIOutput, Classification
from docsorter.redact import redact


class ClaudeClassifier:
    name = "claude"

    def __init__(self, api_key: str, model: str, *, redact_pii: bool = True) -> None:
        try:
            import anthropic
        except ImportError as exc:
            raise ClassifierUnavailable("Install the extra: pip install '.[claude]'") from exc
        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.redact_pii = redact_pii

    def classify(self, text: str) -> Classification:
        anthropic = self._anthropic
        if self.redact_pii:
            # Documents leave the machine here, so mask personal data first.
            text = redact(text)
        try:
            response = self.client.messages.parse(
                model=self.model,
                max_tokens=2048,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": build_user_message(text)}],
                output_format=AIOutput,
                output_config={"effort": "low"},
            )
        except anthropic.APIStatusError as exc:
            raise ClassifierUnavailable(f"Claude API error {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise ClassifierUnavailable("Could not reach the Claude API") from exc

        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise ClassifierUnavailable(f"Claude did not classify ({response.stop_reason})")
        return response.parsed_output.to_classification(f"{self.name}:{self.model}")
