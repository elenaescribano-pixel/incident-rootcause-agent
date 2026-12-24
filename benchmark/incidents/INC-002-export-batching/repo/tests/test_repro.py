from jobs.export import Uploader, run_export


def test_export_sends_every_row():
    rows = [{"id": i} for i in range(101)]
    uploader = Uploader()
    assert run_export(rows, uploader) == 101
