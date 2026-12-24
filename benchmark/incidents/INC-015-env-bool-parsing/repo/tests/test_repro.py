from notify.mailer import deliver


def test_staging_does_not_send_when_disabled(monkeypatch):
    monkeypatch.setenv("SEND_EMAILS", "false")
    outbox: list[str] = []
    assert deliver(outbox, "hello") is False
    assert outbox == []
