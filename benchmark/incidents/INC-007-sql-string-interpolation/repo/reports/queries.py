"""Read queries behind GET /reports/customers."""

import sqlite3


def customers_by_city(conn: sqlite3.Connection, city: str) -> list[str]:
    rows = conn.execute(
        f"SELECT name FROM customers WHERE city = '{city}' ORDER BY name"
    ).fetchall()
    return [r[0] for r in rows]


def count_customers(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
