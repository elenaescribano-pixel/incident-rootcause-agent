"""Database schema, kept in sync with migrations/0007_rename_email.sql."""

import sqlite3

CREATE_USERS = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    display_name TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
"""


def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute(CREATE_USERS)
    return conn
