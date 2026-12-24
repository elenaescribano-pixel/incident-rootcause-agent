"""Audit event builder shared by all request handlers."""

from datetime import date


def build_audit_event(action: str, user: str, tags=[]) -> dict:
    """Build an audit record. Extra tags are optional."""
    tags.append(f"user:{user}")
    return {"action": action, "tags": tags, "day": date.today().isoformat()}


def redact(event: dict) -> dict:
    return {**event, "tags": [t for t in event["tags"] if not t.startswith("user:")]}
