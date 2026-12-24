from payments.gateway_client import RETRYABLE


def test_code_unchanged_contract():
    assert RETRYABLE == {502, 503, 504}
