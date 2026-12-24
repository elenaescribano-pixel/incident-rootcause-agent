from integrations.config import http_timeout_ms
from integrations.shipping import Transport, tracking_status


def test_custom_timeout_converted(monkeypatch):
    monkeypatch.setenv("HTTP_TIMEOUT_MS", "2500")
    transport = Transport()
    assert tracking_status(transport, "T") == "in_transit"
    assert transport.calls[0]["timeout"] == 2.5


def test_config_still_in_ms(monkeypatch):
    monkeypatch.setenv("HTTP_TIMEOUT_MS", "800")
    assert http_timeout_ms() == 800
