"""In-memory wallet used by the payouts service."""

import asyncio


class InsufficientFunds(Exception):
    pass


class Wallet:
    def __init__(self, balance: int) -> None:
        self.balance = balance
        self.audit_log: list[int] = []

    async def _record_audit(self, amount: int) -> None:
        await asyncio.sleep(0.001)
        self.audit_log.append(amount)

    async def withdraw(self, amount: int) -> int:
        current = self.balance
        if current < amount:
            raise InsufficientFunds(f"balance {current} < {amount}")
        await self._record_audit(amount)
        self.balance = current - amount
        return self.balance
