"""Revenue aggregation used by the monthly finance dashboard."""

import sqlite3


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE payments (id INTEGER PRIMARY KEY, amount_cents INTEGER, created_at TEXT)"
    )
    return conn


def revenue_between(conn: sqlite3.Connection, start_date: str, end_date: str) -> int:
    """Total revenue for an inclusive date range given as YYYY-MM-DD strings."""
    row = conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) FROM payments "
        "WHERE created_at >= ? AND created_at <= ?",
        (start_date, end_date),
    ).fetchone()
    return row[0]
