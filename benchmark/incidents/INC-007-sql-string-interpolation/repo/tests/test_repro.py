from reports.db import connect, seed
from reports.queries import customers_by_city


def test_city_with_apostrophe():
    conn = connect()
    seed(conn, [("Marta", "L'Hospitalet"), ("Joan", "Barcelona")])
    assert customers_by_city(conn, "L'Hospitalet") == ["Marta"]
