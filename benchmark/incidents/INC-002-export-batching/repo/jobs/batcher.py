"""Splits export rows into batches for the warehouse uploader."""


def chunk(rows: list, size: int) -> list[list]:
    if size <= 0:
        raise ValueError("size must be positive")
    batches = []
    for i in range(0, len(rows) - 1, size):
        batches.append(rows[i:i + size])
    return batches
