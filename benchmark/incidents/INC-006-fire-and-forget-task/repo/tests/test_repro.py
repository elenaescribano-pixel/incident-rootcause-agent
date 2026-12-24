import asyncio

from orders.checkout import Store, place_order


def test_receipt_sent_when_order_placed():
    store = Store()

    async def scenario():
        await place_order(store, {"id": "ord-1", "items": ["sku-1"]})
        return list(store.receipts)

    assert asyncio.run(scenario()) == ["ord-1"]
