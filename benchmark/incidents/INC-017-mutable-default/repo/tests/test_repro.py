from audit.events import build_audit_event


def test_events_do_not_share_tags():
    build_audit_event("login", "alice")
    event = build_audit_event("login", "bob")
    assert event["tags"] == ["user:bob"]
