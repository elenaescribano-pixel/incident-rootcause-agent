"""FX rates are provided by the treasury service; this is the client stub."""

from decimal import Decimal


def get_rate(base: str, quote: str, fetch) -> Decimal:
    raw = fetch(f"/rates/{base}/{quote}")
    return Decimal(str(raw["rate"]))
