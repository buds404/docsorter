"""HTTP API: security checks, upload, review actions, search, previews and settings."""

import time

import pytest
from fastapi.testclient import TestClient

from docuflow.config import Settings
from docuflow.web.app import create_app


def make_client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings), base_url="http://localhost")


@pytest.fixture
def client(settings):
    with make_client(settings) as c:
        c.headers["X-CSRF-Token"] = c.get("/api/session").json()["csrf_token"]
        yield c


def upload(client: TestClient, path, name=None):  # type: ignore[no-untyped-def]
    with path.open("rb") as fh:
        return client.post("/api/upload", files={"files": (name or path.name, fh)})


def wait_until_processed(client: TestClient, doc_id: int) -> dict:
    for _ in range(200):
        doc = client.get(f"/api/documents/{doc_id}").json()
        if doc["status"] not in ("queued", "processing"):
            return doc
        time.sleep(0.05)
    raise AssertionError("document was not processed in time")


def test_security_headers(client):
    response = client.get("/api/health")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_unknown_host_is_rejected(settings):
    with make_client(settings) as c:
        assert c.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_writes_require_csrf_token(client, samples):
    del client.headers["X-CSRF-Token"]
    assert upload(client, samples["invoice_abc_trading.pdf"]).status_code == 403
    assert client.post("/api/documents/1/approve").status_code == 403


def test_api_token_mode(tmp_path, samples):
    settings = Settings(data_dir=tmp_path, providers="rules", api_token="t0ken", _env_file=None)
    with make_client(settings) as c:
        assert c.get("/api/documents").status_code == 401
        assert c.get("/api/session").status_code == 401
        auth = {"Authorization": "Bearer t0ken"}
        assert c.get("/api/documents", headers=auth).status_code == 200
        with samples["receipt_sunrise_mart.png"].open("rb") as fh:
            response = c.post("/api/upload", files={"files": ("r.png", fh)}, headers=auth)
        assert response.json()["results"][0]["ok"]


def test_upload_review_approve_flow(client, samples, settings):
    result = upload(client, samples["invoice_abc_trading.pdf"], "../../evil name.pdf").json()
    item = result["results"][0]
    assert item["ok"] and item["file"] == "evil name.pdf"  # path parts stripped
    doc = wait_until_processed(client, item["document_id"])
    assert doc["status"] == "needs_review"
    assert doc["category"] == "invoice"
    assert "sha256" not in doc and "staged_path" not in doc
    fields = {f["key"]: f for f in doc["fields"]}
    assert fields["invoice_number"]["value"] == "INV-2026-0142"
    assert fields["invoice_number"]["page"] == 1 and fields["invoice_number"]["source_text"]
    assert doc["pages"][0]["text"].startswith("ABC Trading")

    edited = client.patch(f"/api/documents/{doc['id']}", json={"fields": {"due_date": "nonsense"}})
    assert edited.status_code == 422 and "due_date" in edited.json()["errors"]

    approved = client.post(
        f"/api/documents/{doc['id']}/approve", json={"filename": "ABC - Nov 2026"}
    ).json()
    assert approved["status"] == "approved"
    assert approved["final_path"] == "Invoices/2026/November/ABC - Nov 2026.pdf"
    assert (settings.output / approved["final_path"]).is_file()
    assert [e["kind"] for e in approved["events"]][-2:] == ["edited", "approved"]


def test_batch_upload_reports_each_file(client, samples, tmp_path):
    bad = tmp_path / "notes.pdf"
    bad.write_bytes(b"\x00\x01binary")
    files = [
        ("files", ("a.pdf", samples["purchase_order_xyz.pdf"].read_bytes())),
        ("files", ("b.pdf", bad.read_bytes())),
        ("files", ("c.pdf", samples["purchase_order_xyz.pdf"].read_bytes())),
    ]
    results = client.post("/api/upload", files=files).json()["results"]
    assert [r["ok"] for r in results] == [True, False, False]
    assert "Unrecognized" in results[1]["error"]
    assert results[2]["duplicate"] and results[2]["existing_id"] == results[0]["document_id"]


def test_upload_size_limit(tmp_path):
    settings = Settings(data_dir=tmp_path, providers="rules", max_file_mb=1, _env_file=None)
    with make_client(settings) as c:
        c.headers["X-CSRF-Token"] = c.get("/api/session").json()["csrf_token"]
        response = c.post("/api/upload", files={"files": ("big.txt", b"a" * (1024 * 1024 + 10))})
        assert "larger than 1 MB" in response.json()["results"][0]["error"]


def test_list_search_stats_and_history(client, samples):
    for name in ("invoice_abc_trading.pdf", "purchase_order_xyz.pdf"):
        doc_id = upload(client, samples[name]).json()["results"][0]["document_id"]
        wait_until_processed(client, doc_id)
    listing = client.get("/api/documents", params={"q": "XYZ"}).json()
    assert listing["total"] == 1 and listing["items"][0]["category"] == "purchase_order"
    by_status = client.get("/api/documents", params={"status": "needs_review"}).json()
    assert by_status["total"] == 2
    assert client.get("/api/documents", params={"sort": "nope"}).status_code == 422
    stats = client.get("/api/stats").json()
    assert stats["needs_review"] == 2 and len(stats["recent_documents"]) == 2
    events = client.get("/api/events").json()
    assert {e["kind"] for e in events["items"]} == {"uploaded", "classified"}


def test_preview_and_download(client, samples):
    doc_id = upload(client, samples["bank_statement_bayview.pdf"]).json()["results"][0][
        "document_id"
    ]
    wait_until_processed(client, doc_id)
    preview = client.get(f"/api/documents/{doc_id}/preview/2")
    assert preview.status_code == 200 and preview.content.startswith(b"\x89PNG")
    assert client.get(f"/api/documents/{doc_id}/preview/9").status_code == 404
    download = client.get(f"/api/documents/{doc_id}/file")
    assert download.headers["content-disposition"].startswith("attachment")
    assert "sandbox" in download.headers["content-security-policy"]
    assert client.get("/api/documents/999/file").status_code == 404


def test_reject_and_retry(client, samples):
    doc_id = upload(client, samples["meeting_notes.txt"]).json()["results"][0]["document_id"]
    wait_until_processed(client, doc_id)
    assert client.post(f"/api/documents/{doc_id}/retry").status_code == 200
    wait_until_processed(client, doc_id)
    rejected = client.post(f"/api/documents/{doc_id}/reject", json={"reason": "Not ours"})
    assert rejected.json()["status"] == "rejected"
    assert client.post(f"/api/documents/{doc_id}/approve").status_code == 409


def test_folder_settings(client, samples):
    response = client.put("/api/settings/folders", json={"folders": {"receipt": "../escape"}})
    assert response.status_code == 422
    response = client.put(
        "/api/settings/folders", json={"folders": {"receipt": "Receipts/{year}-{month}"}}
    )
    receipt = next(c for c in response.json() if c["key"] == "receipt")
    assert receipt["folder_template"] == "Receipts/{year}-{month}"
    view = client.get("/api/settings").json()
    assert view["providers"] == ["rules"] and view["claude_configured"] is False
    assert "anthropic_api_key" not in str(view)


def test_api_docs_and_spa_fallback(client):
    assert client.get("/api/docs").status_code == 200
    assert client.get("/api/openapi.json").json()["info"]["title"] == "DocuFlow AI"
    assert client.get("/review/12").status_code == 200  # served by the web app
    assert client.head("/review/12").status_code == 200
    assert client.get("/api/nope").status_code == 404
