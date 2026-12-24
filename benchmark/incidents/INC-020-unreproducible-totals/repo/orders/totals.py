"""Order total calculation. Amounts are integer cents."""

from decimal import ROUND_HALF_EVEN, Decimal


def order_total(lines: list[dict], fx_rate: Decimal, vat_rate: Decimal) -> int:
    subtotal = sum(line["unit_cents"] * line["qty"] for line in lines)
    converted = Decimal(subtotal) * fx_rate
    gross = converted * (Decimal(1) + vat_rate)
    return int(gross.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))
