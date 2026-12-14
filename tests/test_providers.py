import json

import httpx
import pytest

from docsorter.classifiers import ClassifierUnavailable, build_chain
from docsorter.classifiers.ollama import OllamaClassifier
from docsorter.config import Settings
from docsorter.models import DocType


def test_ollama_parses_structured_reply(monkeypatch):
    reply = {
        "doc_type": "invoice",
        "confidence": 0.91,
        "date": "2026-11-28",
        "party": "Acme",
        "amount": 550,
        "currency": "usd",
        "reference": "INV-1",
    }
    sent = {}

    def fake_post(url, json=None, timeout=None):  # noqa: A002
        sent.update(url=url, body=json)
        return httpx.Response(
            200,
            json={"message": {"content": __import__("json").dumps(reply)}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    result = OllamaClassifier("http://localhost:11434", "llama3.2").classify("Invoice ...")
    assert result.doc_type is DocType.INVOICE
    assert result.fields.currency == "USD"
    assert sent["url"].endswith("/api/chat")
    assert sent["body"]["format"]["type"] == "object"  # JSON schema is enforced


def test_ollama_bad_output_raises_unavailable(monkeypatch):
    def fake_post(url, json=None, timeout=None):  # noqa: A002
        return httpx.Response(
            200,
            json={"message": {"content": "sure! it's an invoice"}},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    with pytest.raises(ClassifierUnavailable):
        OllamaClassifier("http://x", "m").classify("text")


def test_ollama_not_running_raises_unavailable():
    with pytest.raises(ClassifierUnavailable):
        OllamaClassifier("http://127.0.0.1:9", "m", timeout_s=2).classify("text")


def test_chain_skips_claude_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    settings = Settings(data_dir=tmp_path, providers="claude,ollama", _env_file=None)
    assert [c.name for c in build_chain(settings)] == ["ollama", "rules"]


def test_unknown_provider_rejected(tmp_path):
    with pytest.raises(ValueError):
        Settings(data_dir=tmp_path, providers="gpt", _env_file=None)


def test_secret_is_not_printed(tmp_path):
    settings = Settings(data_dir=tmp_path, ANTHROPIC_API_KEY="sk-secret-value", _env_file=None)
    assert "sk-secret-value" not in repr(settings)
    assert "sk-secret-value" not in json.dumps(settings.model_dump(mode="json"))
