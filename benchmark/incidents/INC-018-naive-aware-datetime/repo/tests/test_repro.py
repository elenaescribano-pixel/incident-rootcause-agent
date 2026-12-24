from auth.tokens import is_token_expired, parse_token


def test_future_token_not_expired():
    token = parse_token("abc", "2099-01-01T00:00:00+00:00")
    assert is_token_expired(token) is False
