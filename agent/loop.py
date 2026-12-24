"""The agent loop: Plan -> Inspect -> Hypothesize -> Verify -> Report.

The loop drives a policy generator, executes each requested tool in the sandbox,
records a transparent step-by-step trace, enforces a step budget, and runs the
calibration gate before emitting the structured report.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from agent.calibration import calibrate, should_answer
from agent.patching import Edit, PatchError, edits_to_diff
from agent.policies.base import Observation, Policy, Proposal
from agent.report import AgentRun, RootCauseReport, TraceStep, Verification
from agent.tools import Toolbox, ToolError

MAX_STEPS = 24
OBS_CHARS = 2500


def _short(data: dict) -> str:
    text = json.dumps(data, indent=1, default=str)
    return text if len(text) <= OBS_CHARS else text[:OBS_CHARS] + "\n...[truncated]"


def _summary(result: dict) -> str:
    p, f, e = (result.get(k, 0) for k in ("passed", "failed", "errors"))
    return f"{p} passed, {f} failed, {e} errors"


def run_agent(
    incident_id: str, brief: str, repo_dir: Path, policy: Policy, max_steps: int = MAX_STEPS
) -> AgentRun:
    tools = Toolbox(repo_dir)
    steps: list[TraceStep] = []
    gen = policy.run(brief)
    proposal: Proposal | None = None
    try:
        action = next(gen)
        while True:
            if len(steps) >= max_steps:
                gen.close()
                proposal = Proposal(
                    status="insufficient_evidence",
                    confidence=0.0,
                    root_cause="Step budget exhausted before a verified hypothesis was found.",
                    missing_evidence=["step budget exhausted"],
                )
                break
            t0 = time.perf_counter()
            if action.tool:
                try:
                    obs = Observation(True, tools.call(action.tool, action.args))
                except ToolError as exc:
                    obs = Observation(False, {"error": str(exc)})
            else:
                obs = Observation(True, {})
            steps.append(
                TraceStep(
                    index=len(steps) + 1,
                    phase=action.phase,
                    thought=action.thought,
                    tool=action.tool,
                    args={k: v for k, v in action.args.items() if k not in ("phase", "thought")},
                    observation=_short(obs.data) if action.tool else "",
                    ok=obs.ok,
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                    input_tokens=action.input_tokens,
                    output_tokens=action.output_tokens,
                    cost_usd=action.cost_usd,
                )
            )
            action = gen.send(obs)
    except StopIteration as stop:
        proposal = stop.value
    try:
        report = _gate(incident_id, proposal, tools, steps)
        return AgentRun(
            incident_id=incident_id,
            policy=policy.name,
            model=policy.model,
            steps=steps,
            report=report,
            retrieval=tools.search_log,
            files_read=sorted(tools.files_read),
        )
    finally:
        tools.close()


def _gate(incident_id: str, p: Proposal, tools: Toolbox, steps: list[TraceStep]) -> RootCauseReport:
    """Independent verification + calibration. Runs for every policy, always traced."""
    t0 = time.perf_counter()
    baseline = tools.run_pytest()
    reproduced = not baseline["ok"]
    if p.status != "diagnosed" or not p.edits:
        reasons = [] if reproduced else ["no failing test reproduces the reported behaviour"]
        conf = min(p.confidence, 0.30 if not reproduced else 1.0)
        steps.append(
            TraceStep(
                index=len(steps) + 1,
                phase="report",
                tool="run_pytest",
                args={},
                thought="Gate: the policy did not propose a verifiable patch, so the report is a "
                "calibrated refusal.",
                observation=f"baseline: {_summary(baseline)}",
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )
        )
        return RootCauseReport(
            incident_id=incident_id,
            status="insufficient_evidence",
            suspected_file=p.file,
            suspected_lines=p.lines,
            category=p.category,
            root_cause=p.root_cause,
            confidence=min(conf, 0.49),
            evidence=p.evidence,
            missing_evidence=list(dict.fromkeys(p.missing_evidence + reasons)),
            verification=Verification(reproduced=reproduced, fixed=False, before=_summary(baseline)),
        )
    applied, after, diff = True, {}, ""
    try:
        diff = edits_to_diff(tools.workspace.root, [Edit(**e) for e in p.edits])
        after = tools.run_pytest(p.edits)
    except (PatchError, ToolError) as exc:
        applied, after = False, {"error": str(exc)}
    fixed = applied and bool(after.get("ok"))
    conf, reasons = calibrate(p.confidence, reproduced=reproduced, fixed=fixed, applied=applied)
    answer = should_answer(conf)
    steps.append(
        TraceStep(
            index=len(steps) + 1,
            phase="verify",
            tool="run_pytest",
            args={"edits": p.edits},
            thought="Gate: independently re-run the visible tests before and after the proposed "
            f"patch, then calibrate confidence ({p.confidence:.2f} -> {conf:.2f}).",
            observation=f"baseline: {_summary(baseline)}\nafter patch: "
            f"{_summary(after) if applied else after.get('error')}",
            ok=fixed,
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
    )
    verification = Verification(
        reproduced=reproduced,
        fixed=fixed,
        before=_summary(baseline),
        after=_summary(after) if applied else str(after.get("error")),
    )
    if not answer:
        return RootCauseReport(
            incident_id=incident_id,
            status="insufficient_evidence",
            suspected_file=p.file,
            suspected_lines=p.lines,
            category=p.category,
            root_cause=f"Unverified hypothesis (not reported as a fix): {p.root_cause}",
            confidence=conf,
            verification=verification,
            evidence=p.evidence,
            missing_evidence=list(dict.fromkeys(p.missing_evidence + reasons)),
        )
    return RootCauseReport(
        incident_id=incident_id,
        status="diagnosed",
        suspected_file=p.file,
        suspected_lines=p.lines,
        category=p.category,
        root_cause=p.root_cause,
        patch=diff,
        confidence=conf,
        verification=verification,
        evidence=p.evidence,
    )
