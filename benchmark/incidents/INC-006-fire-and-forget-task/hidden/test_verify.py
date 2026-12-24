import asyncio

import pytest

from orders.checkout import Store, place_order


def test_receipts_for_many_orders():
    store = Store()

    async def scenario():
        for i in range(5):
            await place_order(store, {"id": f"o{i}", "items": ["x"]})
        return list(store.receipts)

    assert asyncio.run(scenario()) == [f"o{i}" for i in range(5)]


def test_empty_order_rejected_without_receipt():
    store = Store()
    with pytest.raises(ValueError):
        asyncio.run(place_order(store, {"id": "o9", "items": []}))
    assert store.receipts == []
