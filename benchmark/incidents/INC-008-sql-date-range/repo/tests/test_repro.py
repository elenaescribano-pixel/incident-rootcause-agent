from analytics.revenue import connect, revenue_between


def test_last_day_of_month_included():
    conn = connect()
    conn.executemany(
        "INSERT INTO payments (amount_cents, created_at) VALUES (?, ?)",
        [(1000, "2026-03-01 09:00:00"), (500, "2026-03-31 18:30:00")],
    )
    assert revenue_between(conn, "2026-03-01", "2026-03-31") == 1500
