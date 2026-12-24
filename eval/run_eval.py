"""Run the agent over the benchmark and write data/eval_traces.json.

uv run python -m eval.run_eval                      # deterministic baseline
RCA_MODE=live uv run python -m eval.run_eval --policy llm   # live LLM (API key)
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from agent.calibration import ANSWER_THRESHOLD
from agent.loop import run_agent
from agent.patching import PatchError
from agent.policies.base import Policy
from agent.report import AgentRun
from agent.sandbox import Workspace
from benchmark.schema import Incident, load_all
from eval.metrics import compute

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "data" / "eval_traces.json"
LINE_TOLERANCE = 2


def make_policy(name: str) -> Policy:
    if name == "heuristic":
        from agent.policies.heuristic import HeuristicPolicy

        return HeuristicPolicy()
    if name == "llm":
        from agent.policies.llm import LLMPolicy

        return LLMPolicy()
    raise ValueError(f"unknown policy {name}")


def hidden_verification(inc: Incident, patch: str) -> tuple[bool, str]:
    if not patch:
        return False, "no patch"
    with Workspace(inc.repo_dir) as ws:
        try:
            ws.apply_diff(patch)
        except PatchError as exc:
            return False, f"patch did not apply: {exc}"
        ws.add_tests(inc.hidden_dir)
        result = ws.run_pytest()
        return result.ok, f"{result.passed} passed, {result.failed} failed, {result.errors} errors"


def retrieval_scores(inc: Incident, run: AgentRun) -> dict | None:
    if not inc.answerable or not run.retrieval:
        return None
    ranked = run.retrieval[0]
    top3 = ranked[:3]
    gt = inc.ground_truth.file
    rank = next((i for i, f in enumerate(ranked, 1) if f == gt), None)
    return {
        "precision_at_3": round(sum(f == gt for f in top3) / max(len(top3), 1), 4),
        "hit_at_3": gt in top3,
        "rr": round(1 / rank, 4) if rank else 0.0,
    }


def evaluate(inc: Incident, run: AgentRun) -> dict:
    r = run.report
    gt = inc.ground_truth
    refused = r.status == "insufficient_evidence"
    lines_ok = bool(
        r.suspected_lines
        and gt.lines
        and r.suspected_lines[0] <= gt.lines[1] + LINE_TOLERANCE
        and r.suspected_lines[1] >= gt.lines[0] - LINE_TOLERANCE
    )
    rca = inc.answerable and not refused and r.suspected_file == gt.file and lines_ok
    patch_pass, hidden = (False, "not run")
    if inc.answerable and not refused:
        patch_pass, hidden = hidden_verification(inc, r.patch)
    return {
        "answerable": inc.answerable,
        "refused": refused,
        "rca_correct": rca,
        "category_correct": inc.answerable and r.category == inc.category,
        "patch_pass": patch_pass,
        "hidden_tests": hidden,
        "decision_correct": rca if inc.answerable else refused,
        "confidence": r.confidence,
        "steps": len(run.steps),
        "cost_usd": run.total_cost,
        "tokens": run.total_tokens,
        "retrieval": retrieval_scores(inc, run),
    }


def run_suite(policy_name: str = "heuristic", only: list[str] | None = None) -> dict:
    policy = make_policy(policy_name)
    records = []
    for inc in load_all():
        if only and inc.id not in only:
            continue
        run = run_agent(inc.id, inc.public_brief(), inc.repo_dir, policy)
        ev = evaluate(inc, run)
        records.append(
            {
                "incident": {
                    "id": inc.id,
                    "slug": inc.slug,
                    "title": inc.title,
                    "service": inc.service,
                    "severity": inc.severity,
                    "category": inc.category,
                    "answerable": inc.answerable,
                    "issue": inc.issue,
                    "stacktrace": inc.stacktrace,
                    "ground_truth": inc.ground_truth.model_dump(),
                },
                "run": run.model_dump(mode="json"),
                "evaluation": ev,
            }
        )
        print(
            f"{inc.id}  {run.report.status:<22} rca={ev['rca_correct']!s:<5} "
            f"patch={ev['patch_pass']!s:<5} steps={ev['steps']}"
        )
    return {
        "meta": {
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "policy": policy.name,
            "model": policy.model,
            "answer_threshold": ANSWER_THRESHOLD,
            "line_tolerance": LINE_TOLERANCE,
        },
        "metrics": compute([r["evaluation"] for r in records]),
        "runs": records,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--policy", choices=["heuristic", "llm"], default="heuristic")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", nargs="*", help="incident ids to run")
    args = ap.parse_args()
    result = run_suite(args.policy, args.only)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["metrics"], indent=2))


if __name__ == "__main__":
    main()
