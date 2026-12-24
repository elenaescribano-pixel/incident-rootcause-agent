from jobs.batcher import chunk


def test_exact_multiple():
    assert chunk(list(range(4)), 2) == [[0, 1], [2, 3]]


def test_remainder_of_one_is_kept():
    assert chunk(list(range(5)), 2) == [[0, 1], [2, 3], [4]]


def test_single_and_empty():
    assert chunk([7], 3) == [[7]]
    assert chunk([], 3) == []
