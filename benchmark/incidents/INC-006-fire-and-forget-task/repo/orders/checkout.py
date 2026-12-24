"""Checkout flow: persists the order and emails a receipt."""

import asyncio


class Store:
    def __init__(self) -> None:
        self.orders: list[dict] = []
        self.receipts: list[str] = []

    async def send_receipt(self, order: dict) -> None:
        await asyncio.sleep(0)
        self.receipts.append(order["id"])


async def place_order(store: Store, order: dict) -> str:
    if not order.get("items"):
        raise ValueError("order has no items")
    store.orders.append(order)
    asyncio.create_task(store.send_receipt(order))
    return order["id"]
