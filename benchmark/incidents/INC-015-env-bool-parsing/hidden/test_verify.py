import pytest

from notify.settings import load_settings


@pytest.mark.parametrize("raw", ["false", "False", "0", "no", "off", ""])
def test_falsey_values(monkeypatch, raw):
    monkeypatch.setenv("SEND_EMAILS", raw)
    assert load_settings().send_emails is False


@pytest.mark.parametrize("raw", ["true", "1", "yes", "ON"])
def test_truthy_values(monkeypatch, raw):
    monkeypatch.setenv("SEND_EMAILS", raw)
    assert load_settings().send_emails is True


def test_default_is_off(monkeypatch):
    monkeypatch.delenv("SEND_EMAILS", raising=False)
    assert load_settings().send_emails is False
