"""Environment driven settings for the notification service."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    smtp_host: str
    send_emails: bool
    batch_size: int


def load_settings() -> Settings:
    return Settings(
        smtp_host=os.getenv("SMTP_HOST", "localhost"),
        send_emails=os.getenv("SEND_EMAILS", False),
        batch_size=int(os.getenv("BATCH_SIZE", "100")),
    )
