from catalog.pagination import paginate


def test_full_pages():
    items = list(range(10))
    assert paginate(items, 1, 5).items == [0, 1, 2, 3, 4]
    assert paginate(items, 2, 5).items == [5, 6, 7, 8, 9]


def test_partial_last_page_and_has_next():
    items = list(range(7))
    last = paginate(items, 3, 3)
    assert last.items == [6]
    assert not last.has_next
    assert paginate(items, 1, 3).has_next


def test_every_item_reachable():
    items = list(range(23))
    seen = [x for p in range(1, 5) for x in paginate(items, p, 6).items]
    assert seen == items
