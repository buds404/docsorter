"""Optional cloud AI through the Claude API. Only used if "claude" is listed in
DOCSORTER_PROVIDERS and ANTHROPIC_API_KEY is set. Requires `pip install .[claude]`.

Data protection: only the extracted text is sent (never the file itself), it is capped at
MAX_CHARS_FOR_AI characters, and personal data (emails, phone, account and ID numbers) is
masked first when REDACT_PII is on (the default)."""

from __future__ import annotations

from docuflow.classifiers.base import ClassifierUnavailable, from_ai_output
from docuflow.classifiers.prompt import SYSTEM_PROMPT, build_user_message
from docuflow.models import AIOutput, Classification
from docuflow.redact import redact


class ClaudeClassifier:
    name = "claude"

    def __init__(self, api_key: str, model: str, *, redact_pii: bool = True) -> None:
        try:
            import anthropic
        except ImportError as exc:
            raise ClassifierUnavailable("Install the extra: pip install '.[claude]'") from exc
        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=api_key, timeout=120.0)
        self.model = model
        self.redact_pii = redact_pii

    def classify(self, text: str) -> Classification:
        anthropic = self._anthropic
        if self.redact_pii:
            # The text leaves the machine here, so mask personal data first.
            text = redact(text)
        try:
            response = self.client.messages.parse(
                model=self.model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": build_user_message(text)}],
                output_format=AIOutput,
                output_config={"effort": "low"},  # classification does not need deep thought
            )
        except anthropic.AuthenticationError as exc:
            raise ClassifierUnavailable("Claude API key was rejected") from exc
        except anthropic.RateLimitError as exc:
            raise ClassifierUnavailable("Claude API rate limit reached") from exc
        except anthropic.APIStatusError as exc:
            raise ClassifierUnavailable(f"Claude API error {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise ClassifierUnavailable("Could not reach the Claude API") from exc

        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise ClassifierUnavailable(f"Claude did not classify ({response.stop_reason})")
        return from_ai_output(response.parsed_output, f"{self.name}:{self.model}")
