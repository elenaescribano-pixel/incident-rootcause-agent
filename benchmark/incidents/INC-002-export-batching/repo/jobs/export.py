"""Nightly CSV export job."""

from jobs.batcher import chunk

BATCH_SIZE = 50


class Uploader:
    def __init__(self) -> None:
        self.sent: list[list] = []

    def upload(self, batch: list) -> None:
        self.sent.append(list(batch))


def run_export(rows: list, uploader: Uploader) -> int:
    count = 0
    for batch in chunk(rows, BATCH_SIZE):
        uploader.upload(batch)
        count += len(batch)
    return count
