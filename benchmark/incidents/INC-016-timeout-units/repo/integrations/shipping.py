"""Client for the shipping partner API."""

from integrations.config import http_timeout_ms


class Transport:
    """Thin transport wrapper. `timeout` is in seconds, like httpx and requests."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def get(self, url: str, timeout: float) -> dict:
        self.calls.append({"url": url, "timeout": timeout})
        return {"status": "in_transit"}


def tracking_status(transport: Transport, tracking_id: str) -> str:
    resp = transport.get(
        f"https://shipping.partner.example/track/{tracking_id}",
        timeout=http_timeout_ms(),
    )
    return resp["status"]
