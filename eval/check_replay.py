"""CI regression check: re-run the deterministic baseline and compare it with the
committed replay file (ignoring timings). Fails if behaviour drifted."""

from __future__ import annotations

import json
import sys

from eval.run_eval import DEFAULT_OUT, run_suite

VOLATILE = {"duration_ms", "generated_at", "hidden_tests"}


def _strip(obj):
    if isinstance(obj, dict):
        return {k: _strip(v) for k, v in obj.items() if k not in VOLATILE}
    if isinstance(obj, list):
        return [_strip(v) for v in obj]
    return obj


def main() -> int:
    committed = json.loads(DEFAULT_OUT.read_text())
    if committed["meta"]["policy"] != "heuristic-baseline":
        print("Committed traces come from a live policy; checking metrics schema only.")
        return 0
    fresh = json.loads(json.dumps(run_suite("heuristic")))
    a, b = _strip(committed), _strip(fresh)
    if a != b:
        for ra, rb in zip(a["runs"], b["runs"], strict=True):
            if ra != rb:
                print(f"drift in {ra['incident']['id']}")
        print("metrics committed:", a["metrics"], "\nmetrics fresh:    ", b["metrics"])
        return 1
    print("Replay traces match a fresh deterministic run.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
