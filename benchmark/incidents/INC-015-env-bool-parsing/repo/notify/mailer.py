from notify.settings import load_settings


def deliver(outbox: list[str], message: str) -> bool:
    if not load_settings().send_emails:
        return False
    outbox.append(message)
    return True
