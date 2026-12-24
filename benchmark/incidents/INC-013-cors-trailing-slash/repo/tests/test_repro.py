from fastapi.testclient import TestClient

from web.main import app


def test_production_origin_allowed():
    client = TestClient(app)
    resp = client.get("/health", headers={"Origin": "https://app.example.com"})
    assert resp.headers.get("access-control-allow-origin") == "https://app.example.com"
