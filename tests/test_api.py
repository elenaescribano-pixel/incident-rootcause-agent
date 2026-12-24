import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

TRACES = Path(__file__).parent.parent / "data" / "eval_traces.json"


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 't.db'}", cors_origins=["https://viewer.example.com"]
    )
    with TestClient(create_app(settings)) as c:
        yield c


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok", "mode": "replay"}


def test_list_incidents(client):
    rows = client.get("/api/incidents").json()
    assert len(rows) == 20 and rows[0]["id"] == "INC-001"
    assert {"status", "confidence", "rca_correct", "patch_pass"} <= rows[0].keys()


def test_incident_detail_has_trace_and_patch(client):
    body = client.get("/api/incidents/INC-005").json()
    run = body["run"]
    assert body["incident"]["category"] == "async_concurrency"
    assert run["steps"][0]["phase"] == "plan"
    assert [s["index"] for s in run["steps"]] == list(range(1, len(run["steps"]) + 1))
    assert run["report"]["patch"].startswith("--- a/")


def test_metrics_match_replay_file(client):
    assert client.get("/api/metrics").json() == json.loads(TRACES.read_text())["metrics"]


def test_unknown_incident_404(client):
    assert client.get("/api/incidents/INC-999").status_code == 404
    assert client.get("/incidents/INC-999").status_code == 404


def test_live_runs_disabled_in_replay_mode(client):
    assert client.post("/api/incidents/INC-001/runs").status_code == 403


def test_html_pages_render(client):
    home = client.get("/")
    assert home.status_code == 200 and "Root-Cause Accuracy" in home.text and "INC-020" in home.text
    page = client.get("/incidents/INC-007")
    assert page.status_code == 200 and "Execution trace" in page.text and "d-add" in page.text
    refused = client.get("/incidents/INC-019")
    assert "insufficient evidence" in refused.text and "Missing evidence" in refused.text
    assert client.get("/about").status_code == 200


def test_reseed_is_idempotent(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'r.db'}")
    for _ in range(2):
        with TestClient(create_app(settings)) as c:
            assert len(c.get("/api/incidents").json()) == 20


def test_cors_allowed_origin(client):
    resp = client.options(
        "/api/metrics",
        headers={"Origin": "https://viewer.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == "https://viewer.example.com"


def test_cors_rejects_unknown_origin(client):
    resp = client.get("/api/metrics", headers={"Origin": "https://evil.example.net"})
    assert "access-control-allow-origin" not in resp.headers
    pre = client.options(
        "/api/metrics", headers={"Origin": "https://evil.example.net", "Access-Control-Request-Method": "GET"}
    )
    assert pre.status_code == 400


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("RCA_DATABASE_URL", "postgresql+psycopg://rca:rca@db:5432/rca")
    monkeypatch.setenv("RCA_MODE", "live")
    monkeypatch.setenv("RCA_CORS_ORIGINS", '["https://a.example.com"]')
    s = Settings()
    assert s.database_url.startswith("postgresql") and s.mode == "live"
    assert s.cors_origins == ["https://a.example.com"]
