from pathlib import Path

import pytest

from agent.retrieval import BM25Index, tokenize
from agent.tools import Toolbox, ToolError
from benchmark.schema import get_incident


def test_tokenize_splits_identifiers():
    toks = tokenize("http_timeout_ms getFeatureFlags")
    assert {"http", "timeout", "ms", "get", "feature", "flags"} <= set(toks)


def test_bm25_ranks_relevant_function_first():
    idx = BM25Index(
        {
            "a.py": "def paginate(items, page, size):\n    return items[page:size]\n",
            "b.py": "def send_email(to):\n    return to\n",
        }
    )
    (chunk, _), *_ = idx.search("pagination page size returns fewer items")
    assert chunk.file == "a.py" and chunk.name == "paginate"


@pytest.fixture
def toolbox():
    tb = Toolbox(get_incident("INC-002").repo_dir)
    yield tb
    tb.close()


def test_list_files_and_read_slice(toolbox):
    files = {f["path"] for f in toolbox.list_files()["files"]}
    assert "jobs/batcher.py" in files
    sl = toolbox.read_slice("jobs/batcher.py", 8, 8)
    assert "range(0, len(rows) - 1, size)" in sl["text"]
    assert sl["text"].startswith("   8 |")


def test_read_slice_unknown_file(toolbox):
    with pytest.raises(ToolError):
        toolbox.read_slice("nope.py", 1, 5)


def test_search_excludes_tests_and_logs_queries(toolbox):
    res = toolbox.search_code("batch rows chunk", k=3)["results"]
    assert res and all(not r["file"].startswith("tests/") for r in res)
    assert toolbox.search_log == [[r["file"] for r in res]]


def test_run_pytest_with_edits_never_touches_repo(toolbox):
    original = Path(toolbox.repo_dir, "jobs/batcher.py").read_text()
    edit = {"file": "jobs/batcher.py", "old": "len(rows) - 1", "new": "len(rows)"}
    assert toolbox.run_pytest()["ok"] is False
    fixed = toolbox.run_pytest([edit])
    assert fixed["ok"] is True and "+    for i in range(0, len(rows), size):" in fixed["diff"]
    assert Path(toolbox.repo_dir, "jobs/batcher.py").read_text() == original
    assert toolbox.run_pytest([edit])["cached"] is True


def test_bad_edit_is_a_tool_error(toolbox):
    with pytest.raises(ToolError):
        toolbox.run_pytest([{"file": "jobs/batcher.py", "old": "not there", "new": "x"}])
