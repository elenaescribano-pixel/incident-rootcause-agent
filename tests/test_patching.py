import pytest

from agent.patching import Edit, PatchError, apply_edits, apply_unified_diff, make_unified_diff


def test_edit_roundtrip_through_unified_diff(tmp_path):
    (tmp_path / "m.py").write_text("a = 1\nb = 2\nc = 3\n")
    before = {"m.py": (tmp_path / "m.py").read_text()}
    after = apply_edits(before, [Edit("m.py", "b = 2", "b = 20")])
    diff = make_unified_diff(before, after)
    assert "-b = 2" in diff and "+b = 20" in diff
    apply_unified_diff(tmp_path, diff)
    assert (tmp_path / "m.py").read_text() == "a = 1\nb = 20\nc = 3\n"


def test_ambiguous_edit_rejected():
    with pytest.raises(PatchError, match="matched 2 times"):
        apply_edits({"m.py": "x\nx\n"}, [Edit("m.py", "x", "y")])


def test_context_mismatch_rejected(tmp_path):
    (tmp_path / "m.py").write_text("a = 1\n")
    diff = "--- a/m.py\n+++ b/m.py\n@@ -1,1 +1,1 @@\n-a = 2\n+a = 3\n"
    with pytest.raises(PatchError, match="context mismatch"):
        apply_unified_diff(tmp_path, diff)


def test_path_escape_rejected(tmp_path):
    (tmp_path / "repo").mkdir()
    diff = "--- a/../x.py\n+++ b/../x.py\n@@ -1,1 +1,1 @@\n-a\n+b\n"
    with pytest.raises(PatchError, match="escapes"):
        apply_unified_diff(tmp_path / "repo", diff)


def test_empty_diff_rejected(tmp_path):
    with pytest.raises(PatchError):
        apply_unified_diff(tmp_path, "")
