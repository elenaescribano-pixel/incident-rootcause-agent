from datetime import datetime, timedelta, timezone

from auth.tokens import Token, is_token_expired, parse_token


def test_past_and_future():
    assert is_token_expired(parse_token("a", "2000-01-01T00:00:00+00:00")) is True
    assert is_token_expired(parse_token("b", "2099-01-01T00:00:00+02:00")) is False


def test_just_expired_in_other_offset():
    past = datetime.now(timezone(timedelta(hours=-5))) - timedelta(seconds=1)
    assert is_token_expired(Token("c", past)) is True
