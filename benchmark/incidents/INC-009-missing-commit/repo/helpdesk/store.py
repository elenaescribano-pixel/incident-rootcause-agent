"""Ticket persistence for the helpdesk service (SQLite file database)."""

import sqlite3

SCHEMA = "CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY, title TEXT, status TEXT DEFAULT 'open')"


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute(SCHEMA)
    conn.commit()
    return conn


def create_ticket(conn: sqlite3.Connection, title: str) -> int:
    cur = conn.execute("INSERT INTO tickets (title) VALUES (?)", (title,))
    return cur.lastrowid


def close_ticket(conn: sqlite3.Connection, ticket_id: int) -> None:
    conn.execute("UPDATE tickets SET status = 'closed' WHERE id = ?", (ticket_id,))
    conn.commit()


def get_ticket(conn: sqlite3.Connection, ticket_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, title, status FROM tickets WHERE id = ?", (ticket_id,)
    ).fetchone()
    if row is None:
        return None
    return {"id": row[0], "title": row[1], "status": row[2]}
