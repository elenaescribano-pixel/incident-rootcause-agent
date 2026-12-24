import asyncio

from wallet.account import Wallet
from wallet.payouts import process_payouts


def test_concurrent_payouts_debit_every_amount():
    wallet = Wallet(balance=100)
    asyncio.run(process_payouts(wallet, [10] * 10))
    assert wallet.balance == 0
