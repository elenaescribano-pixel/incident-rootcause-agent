from fastapi.testclient import TestClient

from web.main import app

client = TestClient(app)


def test_preflight_from_production():
    resp = client.options(
        "/health",
        headers={"Origin": "https://app.example.com", "Access-Control-Request-Method": "POST"},
    )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == "https://app.example.com"


def test_unknown_origin_still_blocked():
    resp = client.get("/health", headers={"Origin": "https://evil.example.net"})
    assert "access-control-allow-origin" not in resp.headers


def test_local_dev_origin():
    resp = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert resp.headers["access-control-allow-origin"] == "http://localhost:5173"
