import asyncio

from wallet.account import InsufficientFunds, Wallet
from wallet.payouts import process_payouts


def test_no_lost_updates():
    wallet = Wallet(balance=1000)
    asyncio.run(process_payouts(wallet, [7] * 50))
    assert wallet.balance == 1000 - 350
    assert len(wallet.audit_log) == 50


def test_overdraft_rejected_under_concurrency():
    wallet = Wallet(balance=30)
    results = asyncio.run(process_payouts(wallet, [10] * 5))
    errors = [r for r in results if isinstance(r, InsufficientFunds)]
    assert wallet.balance == 0
    assert len(errors) == 2
