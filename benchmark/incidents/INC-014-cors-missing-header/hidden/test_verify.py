from fastapi.testclient import TestClient

from api.app import app

client = TestClient(app)


def _preflight(headers: str, origin: str = "https://dashboard.example.com"):
    return client.options(
        "/me",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": headers,
        },
    )


def test_authorization_and_request_id_allowed():
    assert _preflight("authorization, x-request-id").status_code == 200


def test_other_origins_still_rejected():
    assert _preflight("authorization", origin="https://evil.example.net").status_code == 400
