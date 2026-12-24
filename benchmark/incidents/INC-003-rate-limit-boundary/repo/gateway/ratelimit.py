"""Sliding window rate limiter for the public API gateway."""

from collections import defaultdict


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.hits: dict[str, list[float]] = defaultdict(list)

    def allow(self, key: str, now: float) -> bool:
        window = [t for t in self.hits[key] if now - t < self.window_seconds]
        if len(window) > self.limit:
            self.hits[key] = window
            return False
        window.append(now)
        self.hits[key] = window
        return True

    def remaining(self, key: str, now: float) -> int:
        window = [t for t in self.hits[key] if now - t < self.window_seconds]
        return max(self.limit - len(window), 0)
