from audit.events import build_audit_event, redact


def test_isolated_defaults():
    a = build_audit_event("a", "u1")
    b = build_audit_event("b", "u2")
    assert a["tags"] == ["user:u1"]
    assert b["tags"] == ["user:u2"]


def test_explicit_tags_respected():
    event = build_audit_event("export", "carol", ["pii"])
    assert event["tags"] == ["pii", "user:carol"]
    assert redact(event)["tags"] == ["pii"]
