"""Async data access for user profiles."""

import asyncio
from dataclasses import dataclass


@dataclass
class User:
    id: int
    first_name: str
    last_name: str


class FakeDB:
    def __init__(self, rows: dict[int, User]) -> None:
        self.rows = rows


async def fetch_user(db: FakeDB, user_id: int) -> User:
    await asyncio.sleep(0)
    return db.rows[user_id]
