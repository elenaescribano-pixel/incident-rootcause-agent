import os


def http_timeout_ms() -> int:
    """Upstream timeout in milliseconds (HTTP_TIMEOUT_MS)."""
    return int(os.getenv("HTTP_TIMEOUT_MS", "5000"))
