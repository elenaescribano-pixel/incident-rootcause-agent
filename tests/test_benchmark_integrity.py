"""The benchmark itself is tested: every incident must be well formed, fail before
the reference fix, and pass (visible and hidden tests) after it."""

import re

import pytest

from agent.patching import Edit, edits_to_diff
from agent.sandbox import Workspace
from benchmark.schema import CATEGORIES, load_all

INCIDENTS = load_all()
ANSWERABLE = [i for i in INCIDENTS if i.answerable]
FRAME = re.compile(r'File "([^"]+)", line (\d+), in \S+\n\s+(.+)')


def test_suite_shape():
    assert len(INCIDENTS) == 20
    assert len({i.id for i in INCIDENTS}) == 20
    assert all(i.category in CATEGORIES for i in INCIDENTS)
    assert sum(not i.answerable for i in INCIDENTS) == 2
    assert len({i.category for i in ANSWERABLE}) >= 8


@pytest.mark.parametrize("inc", INCIDENTS, ids=lambda i: i.id)
def test_manifest_consistency(inc):
    assert inc.repo_dir.is_dir() and inc.hidden_dir.is_dir()
    if inc.answerable:
        assert inc.ground_truth.lines is not None
        assert inc.gold_fix, "answerable incidents need a reference fix"
    else:
        assert inc.category == "insufficient_evidence"
        assert inc.ground_truth.file is None


@pytest.mark.parametrize("inc", INCIDENTS, ids=lambda i: i.id)
def test_stack_frames_point_at_real_code(inc):
    for path, line, code in FRAME.findall(inc.stacktrace):
        f = inc.repo_dir / path
        if f.exists():
            assert f.read_text().splitlines()[int(line) - 1].strip() == code.strip()


@pytest.mark.parametrize("inc", INCIDENTS, ids=lambda i: i.id)
def test_buggy_repo_behaviour(inc):
    """Answerable: the visible repro and the hidden test both fail on the buggy code.
    Unanswerable: nothing fails, so there is no evidence to act on."""
    with Workspace(inc.repo_dir) as ws:
        ws.add_tests(inc.hidden_dir)
        result = ws.run_pytest()
        if inc.answerable:
            assert any("test_hidden_" not in t for t in result.failing_tests), result.output
            assert any("test_hidden_" in t for t in result.failing_tests), result.output
        else:
            assert result.ok, result.output


@pytest.mark.parametrize("inc", ANSWERABLE, ids=lambda i: i.id)
def test_reference_fix_passes_via_unified_diff(inc):
    with Workspace(inc.repo_dir) as ws:
        diff = edits_to_diff(ws.root, [Edit(**e.model_dump()) for e in inc.gold_fix])
        assert diff.startswith("--- a/")
        ws.apply_diff(diff)
        ws.add_tests(inc.hidden_dir)
        result = ws.run_pytest()
        assert result.ok, result.output
