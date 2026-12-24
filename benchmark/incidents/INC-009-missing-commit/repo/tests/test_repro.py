from helpdesk.store import connect, create_ticket, get_ticket


def test_ticket_visible_to_other_workers(tmp_path):
    db = str(tmp_path / "helpdesk.db")
    api_conn = connect(db)
    ticket_id = create_ticket(api_conn, "Printer on fire")
    worker_conn = connect(db)
    assert get_ticket(worker_conn, ticket_id) == {
        "id": ticket_id, "title": "Printer on fire", "status": "open"
    }
