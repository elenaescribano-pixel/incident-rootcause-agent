from gateway.ratelimit import SlidingWindowLimiter


def test_limit_is_exact():
    limiter = SlidingWindowLimiter(limit=3, window_seconds=10)
    assert [limiter.allow("k", float(i)) for i in range(4)] == [True, True, True, False]


def test_window_expires():
    limiter = SlidingWindowLimiter(limit=2, window_seconds=10)
    assert limiter.allow("k", 0.0) and limiter.allow("k", 1.0)
    assert not limiter.allow("k", 2.0)
    assert limiter.allow("k", 11.5)


def test_keys_are_independent():
    limiter = SlidingWindowLimiter(limit=1, window_seconds=10)
    assert limiter.allow("a", 0.0)
    assert limiter.allow("b", 0.0)
    assert not limiter.allow("a", 1.0)
