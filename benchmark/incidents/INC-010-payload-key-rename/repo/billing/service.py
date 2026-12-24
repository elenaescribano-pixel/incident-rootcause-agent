from billing.client import fetch_invoice_payload
from billing.mapper import Invoice, to_invoice


def get_invoice(invoice_id: str) -> Invoice:
    return to_invoice(fetch_invoice_payload(invoice_id))
