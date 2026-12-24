import pytest

from payments.gateway_client import UpstreamError, charge


def test_retries_then_succeeds():
    calls = []

    def send(payload):
        calls.append(payload)
        if len(calls) < 3:
            raise UpstreamError(502)
        return {"ok": True}

    assert charge(send, {"amount": 10}, sleep=lambda s: None) == {"ok": True}
    assert len(calls) == 3


def test_non_retryable_raises_immediately():
    def send(payload):
        raise UpstreamError(400)

    with pytest.raises(UpstreamError):
        charge(send, {}, sleep=lambda s: None)


def test_gives_up_after_retries():
    def send(payload):
        raise UpstreamError(502)

    with pytest.raises(UpstreamError):
        charge(send, {}, retries=2, sleep=lambda s: None)
