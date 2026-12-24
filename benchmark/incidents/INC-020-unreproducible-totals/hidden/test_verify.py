from decimal import Decimal

from orders.totals import order_total


def test_contract_unchanged():
    assert order_total([{"unit_cents": 100, "qty": 3}], Decimal("1"), Decimal("0")) == 300
