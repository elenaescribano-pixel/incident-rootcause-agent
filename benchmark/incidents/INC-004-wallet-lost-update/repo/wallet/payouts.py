"""Fans out payout requests for a single wallet."""

import asyncio

from wallet.account import Wallet


async def process_payouts(wallet: Wallet, amounts: list[int]) -> list:
    return await asyncio.gather(
        *(wallet.withdraw(a) for a in amounts), return_exceptions=True
    )
