"""Maps upstream invoice payloads to the internal Invoice model."""

from dataclasses import dataclass


@dataclass
class Invoice:
    id: str
    amount: float
    currency: str
    email: str


def to_invoice(payload: dict) -> Invoice:
    return Invoice(
        id=payload["invoice_id"],
        amount=payload["amount"] / 100,
        currency=payload["currency"],
        email=payload["customer_email"],
    )
