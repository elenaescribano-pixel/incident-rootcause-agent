"""Profile service used by GET /users/{id}/display-name."""

from users.repository import FakeDB, fetch_user


async def get_display_name(db: FakeDB, user_id: int) -> str:
    user = fetch_user(db, user_id)
    return f"{user.first_name} {user.last_name}"


def initials(first: str, last: str) -> str:
    return f"{first[:1]}{last[:1]}".upper()
