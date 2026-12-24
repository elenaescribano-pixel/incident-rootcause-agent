from analytics.revenue import connect, revenue_between


def _conn(rows):
    conn = connect()
    conn.executemany("INSERT INTO payments (amount_cents, created_at) VALUES (?, ?)", rows)
    return conn


def test_inclusive_bounds_with_timestamps():
    conn = _conn([(1, "2026-03-01 00:00:00"), (2, "2026-03-31 23:59:59"), (4, "2026-04-01 00:00:00")])
    assert revenue_between(conn, "2026-03-01", "2026-03-31") == 3


def test_excludes_previous_day():
    conn = _conn([(10, "2026-02-28 23:59:59"), (20, "2026-03-01 00:00:01")])
    assert revenue_between(conn, "2026-03-01", "2026-03-01") == 20
