from billing.service import get_invoice


def test_get_invoice():
    inv = get_invoice("inv-1")
    assert inv.amount == 12.5
    assert inv.currency == "EUR"
