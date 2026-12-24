import asyncio

from users.repository import FakeDB, User
from users.service import get_display_name


def test_display_name():
    db = FakeDB({1: User(1, "Ada", "Lovelace")})
    assert asyncio.run(get_display_name(db, 1)) == "Ada Lovelace"
