import json
import time

import httpx
import pytest

from docuflow.classifiers import ClassifierUnavailable, build_chain
from docuflow.classifiers.ollama import OllamaClassifier
from docuflow.config import Settings, _apply_legacy_env
from docuflow.db import Document, DocumentStatus
from docuflow.watcher import InboxWatcher


def test_ollama_parses_structured_reply(monkeypatch):
    reply = {
        "category": "invoice",
        "confidence": 0.91,
        "fields": [
            {"key": "vendor_name", "value": "Acme", "source_text": "Acme"},
            {"key": "made_up_field", "value": "x"},
        ],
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
    assert result.category == "invoice"
    assert set(result.fields) == {"vendor_name"}
    assert sent["url"].endswith("/api/chat")
    assert sent["body"]["format"]["type"] == "object"  # the JSON schema is enforced
    assert sent["body"]["options"]["temperature"] == 0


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


def test_v1_environment_variables_still_work(monkeypatch, tmp_path):
    monkeypatch.setenv("DOCSORTER_MAX_FILE_MB", "7")
    monkeypatch.delenv("DOCUFLOW_MAX_FILE_MB", raising=False)
    _apply_legacy_env()
    assert Settings(data_dir=tmp_path, _env_file=None).max_file_mb == 7


def test_watcher_processes_new_files_and_beats(pipeline, settings, copy_of, tmp_path):
    heartbeat = tmp_path / "beat"
    watcher = InboxWatcher(pipeline, settings.inbox, heartbeat=heartbeat)
    target = settings.inbox / "po.pdf"
    target.write_bytes(copy_of("purchase_order_xyz.pdf").read_bytes())
    assert watcher.scan_once() == 0  # waits until the size is stable
    assert watcher.scan_once() == 1
    assert watcher.scan_once() == 0  # not processed twice
    assert time.time() - heartbeat.stat().st_mtime < 5
    assert target.exists()  # originals are kept by default
    with pipeline.db.session() as session:
        doc = session.query(Document).one()
        assert doc.source == "watcher" and doc.status == DocumentStatus.NEEDS_REVIEW
