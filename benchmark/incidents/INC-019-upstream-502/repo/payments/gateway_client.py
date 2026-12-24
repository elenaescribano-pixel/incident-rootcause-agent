"""Client for the internal payments gateway with bounded retries."""

import time


class UpstreamError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"upstream returned {status}")
        self.status = status


RETRYABLE = {502, 503, 504}


def charge(send, payload: dict, retries: int = 2, backoff: float = 0.2, sleep=time.sleep) -> dict:
    """Call `send(payload)` and retry transient gateway errors with linear backoff."""
    attempt = 0
    while True:
        try:
            return send(payload)
        except UpstreamError as exc:
            if exc.status not in RETRYABLE or attempt >= retries:
                raise
            attempt += 1
            sleep(backoff * attempt)
