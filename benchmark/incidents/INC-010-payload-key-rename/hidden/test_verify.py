from billing.mapper import to_invoice


def test_mapping_uses_v2_fields():
    inv = to_invoice({"invoice_id": "a", "amount_cents": 999, "currency": "USD", "customer_email": "e@x.io"})
    assert inv.id == "a"
    assert inv.amount == 9.99
    assert inv.email == "e@x.io"
