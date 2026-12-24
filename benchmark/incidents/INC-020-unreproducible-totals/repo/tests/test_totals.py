from decimal import Decimal

from orders.fx import get_rate
from orders.totals import order_total


def test_total_with_vat():
    lines = [{"unit_cents": 1000, "qty": 2}, {"unit_cents": 250, "qty": 1}]
    assert order_total(lines, Decimal("1"), Decimal("0.21")) == 2722


def test_fx_conversion():
    assert order_total([{"unit_cents": 1000, "qty": 1}], Decimal("1.1"), Decimal("0")) == 1100


def test_rate_parsing():
    assert get_rate("EUR", "USD", lambda path: {"rate": 1.0842}) == Decimal("1.0842")
