from fastapi.testclient import TestClient

from api.app import app


def test_preflight_for_bearer_token_request():
    client = TestClient(app)
    resp = client.options(
        "/me",
        headers={
            "Origin": "https://dashboard.example.com",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert resp.status_code == 200
