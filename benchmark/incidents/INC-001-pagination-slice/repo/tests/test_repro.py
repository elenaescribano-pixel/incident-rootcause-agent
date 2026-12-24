from catalog.service import list_products


def test_first_page_has_requested_size():
    page = list_products(page=1, size=20)
    assert len(page.items) == 20
