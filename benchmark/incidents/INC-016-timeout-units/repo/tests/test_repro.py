from integrations.shipping import Transport, tracking_status


def test_timeout_is_five_seconds(monkeypatch):
    monkeypatch.delenv("HTTP_TIMEOUT_MS", raising=False)
    transport = Transport()
    tracking_status(transport, "TRK1")
    assert transport.calls[0]["timeout"] == 5.0
