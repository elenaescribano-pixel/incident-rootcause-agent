from gateway.ratelimit import SlidingWindowLimiter


def test_free_tier_allows_exactly_limit_requests():
    limiter = SlidingWindowLimiter(limit=5, window_seconds=60)
    results = [limiter.allow("tenant-a", now=float(i)) for i in range(6)]
    assert results == [True] * 5 + [False]
