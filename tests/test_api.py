import re

import pytest
from fastapi.testclient import TestClient

from docsorter.config import Settings
from docsorter.web.app import create_app


def make_client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings), base_url="http://localhost")


def csrf_of(client: TestClient) -> str:
    html = client.get("/").text
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


@pytest.fixture
def client(settings):
    return make_client(settings)


def test_dashboard_has_security_headers(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_upload_requires_csrf(client, samples):
    with samples["invoice_acme.pdf"].open("rb") as fh:
        response = client.post("/api/upload", files={"files": ("i.pdf", fh, "application/pdf")})
    assert response.status_code == 403


def test_upload_and_list(client, samples):
    token = csrf_of(client)
    with samples["invoice_acme.pdf"].open("rb") as fh:
        response = client.post(
            "/api/upload",
            files={"files": ("../../evil name.pdf", fh, "application/pdf")},
            headers={"X-CSRF-Token": token},
        )
    body = response.json()
    assert response.status_code == 200, body
    result = body["results"][0]
    assert result["ok"] and result["file"] == "evil name.pdf"  # path parts stripped
    assert result["document"]["doc_type"] == "invoice"
    assert "sha256" not in result["document"]

    assert client.get("/api/stats").json()["total"] == 1
    assert client.get("/api/documents").json()[0]["doc_type"] == "invoice"


def test_upload_rejects_disguised_file(client):
    token = csrf_of(client)
    response = client.post(
        "/api/upload",
        files={"files": ("invoice.pdf", b"MZ\x90\x00" + b"\x00" * 64, "application/pdf")},
        headers={"X-CSRF-Token": token},
    )
    result = response.json()["results"][0]
    assert not result["ok"]


def test_upload_size_limit(tmp_path):
    settings = Settings(data_dir=tmp_path, providers="rules", max_file_mb=1, _env_file=None)
    client = make_client(settings)
    token = csrf_of(client)
    response = client.post(
        "/api/upload",
        files={"files": ("big.txt", b"a" * (1024 * 1024 + 10), "text/plain")},
        headers={"X-CSRF-Token": token},
    )
    assert response.json()["results"][0]["error"] == "File is too large"
    assert not any((tmp_path / "tmp").iterdir())  # temp file cleaned up


def test_review_and_approve(client, samples):
    token = csrf_of(client)
    with samples["meeting_notes.txt"].open("rb") as fh:
        client.post(
            "/api/upload",
            files={"files": ("notes.txt", fh, "text/plain")},
            headers={"X-CSRF-Token": token},
        )
    queue = client.get("/api/review").json()
    assert len(queue) == 1
    response = client.post(
        f"/api/documents/{queue[0]['id']}/approve",
        json={"doc_type": "contract"},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "organized"
    assert client.get("/api/review").json() == []


def test_untrusted_host_is_rejected(settings):
    client = TestClient(create_app(settings), base_url="http://evil.example")
    assert client.get("/").status_code == 400


def test_api_token_mode(tmp_path):
    settings = Settings(
        data_dir=tmp_path, providers="rules", api_token="s3cret-token", _env_file=None
    )
    client = make_client(settings)
    assert client.get("/api/stats").status_code == 401
    ok = client.get("/api/stats", headers={"Authorization": "Bearer s3cret-token"})
    assert ok.status_code == 200
    token = csrf_of(client)
    denied = client.post(
        "/api/upload",
        files={"files": ("a.txt", b"hello", "text/plain")},
        headers={"X-CSRF-Token": token},
    )
    assert denied.status_code == 401
