from accounts.lookup import find_user_by_email
from accounts.schema import init_db


def test_login_lookup():
    conn = init_db()
    conn.execute("INSERT INTO users (email, display_name) VALUES ('ana@example.com', 'Ana')")
    assert find_user_by_email(conn, "Ana@Example.com")["display_name"] == "Ana"
