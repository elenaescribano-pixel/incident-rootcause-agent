"""Session token helpers."""

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class Token:
    value: str
    expires_at: datetime


def parse_token(value: str, expires_iso: str) -> Token:
    # Identity provider sends ISO 8601 with offset, e.g. 2026-05-01T10:00:00+00:00
    return Token(value=value, expires_at=datetime.fromisoformat(expires_iso))


def is_token_expired(token: Token) -> bool:
    return datetime.now() >= token.expires_at


def refresh_window(token: Token) -> timedelta:
    return timedelta(minutes=5)
