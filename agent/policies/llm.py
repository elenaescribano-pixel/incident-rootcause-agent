"""Live LLM policy: a manual tool-use loop on the Anthropic Messages API.

Every tool call carries a `phase` and a `thought`, so the model's reasoning is
recorded step by step in the same trace format as the baseline. The model ends the
episode by calling `submit_report`; the loop's calibration gate then verifies it.
Enable with RCA_MODE=live and an API key (see app/settings.py).
"""

from __future__ import annotations

import json
import os
from typing import Any

from agent.policies.base import Action, Observation, Policy, PolicyGen, Proposal
from agent.tools import TOOL_SPECS

DEFAULT_MODEL = "claude-opus-5-5"
# USD per million tokens (input, output).
PRICES = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
PHASES = ["plan", "inspect", "hypothesize", "verify"]

SYSTEM_PROMPT = """You are an incident root-cause agent for Python backend services.
Work in explicit phases: plan, inspect, hypothesize, verify. Use the tools to gather
evidence; do not guess file contents. A hypothesis only counts once a minimal patch
makes the repository's failing tests pass under run_pytest.

Calibrated refusal: if you cannot reproduce the failure, if the evidence points
outside this repository, or if no patch verifies, call submit_report with
status "insufficient_evidence", say what evidence is missing, and do not invent a fix.
A wrong fix is worse than an honest refusal.

Keep patches minimal: change only the lines needed to fix the root cause."""

_PHASE_PROPS = {
    "phase": {"type": "string", "enum": PHASES, "description": "Which loop phase this call serves."},
    "thought": {"type": "string", "description": "One or two sentences: why this call, now."},
}

SUBMIT_SPEC = {
    "name": "submit_report",
    "description": "Finish the investigation with a structured root-cause report.",
    "input_schema": {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["diagnosed", "insufficient_evidence"]},
            "file": {"type": "string"},
            "start_line": {"type": "integer"},
            "end_line": {"type": "integer"},
            "category": {
                "type": "string",
                "enum": [
                    "off_by_one",
                    "async_concurrency",
                    "sql_query",
                    "schema_mismatch",
                    "cors_config",
                    "env_config",
                    "mutable_state",
                    "timezone",
                    "stale_cache",
                    "other",
                ],
            },
            "root_cause": {"type": "string"},
            "edits": TOOL_SPECS[3]["input_schema"]["properties"]["edits"],
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "evidence": {"type": "array", "items": {"type": "string"}},
            "missing_evidence": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["status", "root_cause", "confidence"],
    },
}


def tool_definitions() -> list[dict]:
    tools = []
    for spec in TOOL_SPECS:
        schema = json.loads(json.dumps(spec["input_schema"]))
        schema["properties"] = {**_PHASE_PROPS, **schema["properties"]}
        schema["required"] = ["phase", "thought", *schema["required"]]
        tools.append({**spec, "input_schema": schema})
    return [*tools, SUBMIT_SPEC]


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = PRICES.get(model, PRICES[DEFAULT_MODEL])
    return round((input_tokens * pin + output_tokens * pout) / 1_000_000, 6)


class LLMPolicy(Policy):
    name = "llm"

    def __init__(
        self, client: Any | None = None, model: str | None = None, max_turns: int = 20, effort: str = "medium"
    ) -> None:
        self.model = model or os.getenv("LLM_MODEL", DEFAULT_MODEL)
        self.max_turns = max_turns
        self.effort = effort
        if client is None:
            import anthropic  # optional dependency: uv sync --extra llm

            client = anthropic.Anthropic()
        self.client = client

    def _create(self, messages: list) -> Any:
        return self.client.messages.create(
            model=self.model,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=tool_definitions(),
            output_config={"effort": self.effort},
            messages=messages,
        )

    def run(self, brief: str) -> PolicyGen:
        messages: list = [{"role": "user", "content": brief}]
        nudged = False
        for _ in range(self.max_turns):
            resp = self._create(messages)
            usage = getattr(resp, "usage", None)
            tin = getattr(usage, "input_tokens", 0) or 0
            tout = getattr(usage, "output_tokens", 0) or 0
            messages.append({"role": "assistant", "content": resp.content})
            if getattr(resp, "stop_reason", None) == "refusal":
                return Proposal(
                    status="insufficient_evidence", confidence=0.0, root_cause="The model declined to answer."
                )
            calls = [b for b in resp.content if getattr(b, "type", None) == "tool_use"]
            if not calls:
                if nudged:
                    break
                nudged = True
                messages.append({"role": "user", "content": "Call submit_report to finish."})
                continue
            results = []
            for i, call in enumerate(calls):
                args = dict(call.input)
                usage_kw = (
                    {"input_tokens": tin, "output_tokens": tout, "cost_usd": cost_usd(self.model, tin, tout)}
                    if i == 0
                    else {}
                )
                if call.name == "submit_report":
                    yield Action("report", args.get("root_cause", "")[:300], None, {}, **usage_kw)
                    return _to_proposal(args)
                phase = args.get("phase") if args.get("phase") in PHASES else "inspect"
                obs: Observation = yield Action(phase, args.get("thought", ""), call.name, args, **usage_kw)
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": json.dumps(obs.data, default=str)[:12000],
                        "is_error": not obs.ok,
                    }
                )
            messages.append({"role": "user", "content": results})
        return Proposal(
            status="insufficient_evidence",
            confidence=0.0,
            root_cause="The model did not submit a report within the turn budget.",
            missing_evidence=["turn budget exhausted"],
        )


def _to_proposal(a: dict) -> Proposal:
    start, end = a.get("start_line"), a.get("end_line") or a.get("start_line")
    return Proposal(
        status=a.get("status", "insufficient_evidence"),
        root_cause=a.get("root_cause", ""),
        confidence=float(a.get("confidence", 0.0)),
        file=a.get("file"),
        lines=(int(start), int(end)) if start else None,
        category=a.get("category"),
        edits=list(a.get("edits") or []),
        evidence=list(a.get("evidence") or []),
        missing_evidence=list(a.get("missing_evidence") or []),
    )
