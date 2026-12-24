"""Client for the upstream invoicing service (v2 API)."""


def fetch_invoice_payload(invoice_id: str) -> dict:
    # Simulated response of GET https://invoicing.internal/v2/invoices/{id}
    return {
        "invoice_id": invoice_id,
        "amount_cents": 1250,
        "currency": "EUR",
        "customer_email": "ops@example.com",
    }
