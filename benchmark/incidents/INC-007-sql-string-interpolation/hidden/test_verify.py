from reports.db import connect, seed
from reports.queries import count_customers, customers_by_city


def test_plain_city():
    conn = connect()
    seed(conn, [("B", "Madrid"), ("A", "Madrid"), ("C", "Sevilla")])
    assert customers_by_city(conn, "Madrid") == ["A", "B"]


def test_injection_payload_is_treated_as_data():
    conn = connect()
    seed(conn, [("A", "Madrid")])
    assert customers_by_city(conn, "x' OR '1'='1") == []
    assert count_customers(conn) == 1
