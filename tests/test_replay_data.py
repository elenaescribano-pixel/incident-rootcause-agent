"""The committed replay file must be complete and internally consistent."""

import json
from pathlib import Path

from benchmark.schema import load_all
from eval.metrics import compute

DATA = json.loads((Path(__file__).parent.parent / "data" / "eval_traces.json").read_text())


def test_all_incidents_present():
    assert [r["incident"]["id"] for r in DATA["runs"]] == [i.id for i in load_all()]


def test_metrics_recompute_from_records():
    assert compute([r["evaluation"] for r in DATA["runs"]]) == DATA["metrics"]


def test_no_patch_on_refusals_and_traces_nonempty():
    for r in DATA["runs"]:
        rep = r["run"]["report"]
        assert r["run"]["steps"]
        if rep["status"] == "insufficient_evidence":
            assert rep["patch"] == ""
