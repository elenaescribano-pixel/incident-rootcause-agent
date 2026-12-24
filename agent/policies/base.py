"""Policy interface. A policy is a generator: it yields Actions, receives tool
observations back, and finally returns a Proposal. The loop owns tool execution,
tracing, budgets and calibration, so every policy is evaluated identically."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass, field

from agent.report import Phase


@dataclass
class Action:
    phase: Phase
    thought: str
    tool: str | None = None
    args: dict = field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


@dataclass
class Observation:
    ok: bool
    data: dict


@dataclass
class Proposal:
    status: str  # "diagnosed" or "insufficient_evidence"
    root_cause: str
    confidence: float
    file: str | None = None
    lines: tuple[int, int] | None = None
    category: str | None = None
    edits: list[dict] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    missing_evidence: list[str] = field(default_factory=list)


PolicyGen = Generator[Action, Observation, Proposal]


class Policy:
    name = "base"
    model: str | None = None

    def run(self, brief: str) -> PolicyGen:  # pragma: no cover - interface
        raise NotImplementedError
