import asyncio
import warnings

from users.repository import FakeDB, User
from users.service import get_display_name, initials


def test_display_name_without_unawaited_warnings():
    db = FakeDB({2: User(2, "Grace", "Hopper")})
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        assert asyncio.run(get_display_name(db, 2)) == "Grace Hopper"


def test_initials_untouched():
    assert initials("grace", "hopper") == "GH"
