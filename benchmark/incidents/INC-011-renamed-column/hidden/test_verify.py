from accounts.lookup import count_users, find_user_by_email
from accounts.schema import init_db


def test_lookup_and_miss():
    conn = init_db()
    conn.execute("INSERT INTO users (email, display_name) VALUES ('bo@example.com', 'Bo')")
    assert find_user_by_email(conn, "bo@example.com") == {"id": 1, "display_name": "Bo"}
    assert find_user_by_email(conn, "nobody@example.com") is None
    assert count_users(conn) == 1
