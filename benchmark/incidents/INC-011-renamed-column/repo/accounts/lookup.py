"""User lookups used by the login flow."""

import sqlite3


def find_user_by_email(conn: sqlite3.Connection, email: str) -> dict | None:
    row = conn.execute(
        "SELECT id, display_name FROM users WHERE email_address = ?", (email.lower(),)
    ).fetchone()
    return None if row is None else {"id": row[0], "display_name": row[1]}


def count_users(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
