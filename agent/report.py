"""Structured outputs: the root-cause report and the execution trace."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Phase = Literal["plan", "inspect", "hypothesize", "verify", "report"]
Status = Literal["diagnosed", "insufficient_evidence"]


class Verification(BaseModel):
    reproduced: bool = Field(description="Visible tests failed before the patch.")
    fixed: bool = Field(description="Visible tests pass after the patch.")
    before: str = ""
    after: str = ""


class RootCauseReport(BaseModel):
    incident_id: str
    status: Status
    suspected_file: str | None = None
    suspected_lines: tuple[int, int] | None = None
    category: str | None = None
    root_cause: str
    patch: str = Field(default="", description="Minimal unified diff.")
    confidence: float = Field(ge=0.0, le=1.0)
    verification: Verification | None = None
    evidence: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)


class TraceStep(BaseModel):
    index: int
    phase: Phase
    thought: str
    tool: str | None = None
    args: dict = Field(default_factory=dict)
    observation: str = ""
    ok: bool = True
    duration_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class AgentRun(BaseModel):
    incident_id: str
    policy: str
    model: str | None = None
    steps: list[TraceStep]
    report: RootCauseReport
    retrieval: list[list[str]] = Field(default_factory=list)
    files_read: list[str] = Field(default_factory=list)

    @property
    def total_cost(self) -> float:
        return round(sum(s.cost_usd for s in self.steps), 6)

    @property
    def total_tokens(self) -> int:
        return sum(s.input_tokens + s.output_tokens for s in self.steps)
