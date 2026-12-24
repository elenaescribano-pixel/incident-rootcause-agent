from helpdesk.store import close_ticket, connect, create_ticket, get_ticket


def test_ticket_survives_connection_close(tmp_path):
    db = str(tmp_path / "h.db")
    conn = connect(db)
    tid = create_ticket(conn, "VPN down")
    conn.close()
    assert get_ticket(connect(db), tid)["title"] == "VPN down"


def test_close_ticket_still_works(tmp_path):
    db = str(tmp_path / "h.db")
    conn = connect(db)
    tid = create_ticket(conn, "x")
    close_ticket(conn, tid)
    assert get_ticket(connect(db), tid)["status"] == "closed"
