"""SQLModel tables: incidents, agent runs and their trace steps."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, Column, Text
from sqlmodel import Field, SQLModel


class IncidentRow(SQLModel, table=True):
    __tablename__ = "incidents"

    id: str = Field(primary_key=True)
    slug: str
    title: str
    service: str
    severity: str
    category: str
    answerable: bool
    issue: str = Field(sa_column=Column(Text))
    stacktrace: str = Field(default="", sa_column=Column(Text))
    ground_truth: dict = Field(default_factory=dict, sa_column=Column(JSON))


class RunRow(SQLModel, table=True):
    __tablename__ = "runs"

    id: int | None = Field(default=None, primary_key=True)
    incident_id: str = Field(foreign_key="incidents.id", index=True)
    policy: str
    model: str | None = None
    status: str
    confidence: float
    report: dict = Field(default_factory=dict, sa_column=Column(JSON))
    evaluation: dict = Field(default_factory=dict, sa_column=Column(JSON))
    retrieval: list = Field(default_factory=list, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class TraceStepRow(SQLModel, table=True):
    __tablename__ = "trace_steps"

    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="runs.id", index=True)
    index: int
    phase: str
    thought: str = Field(sa_column=Column(Text))
    tool: str | None = None
    args: dict = Field(default_factory=dict, sa_column=Column(JSON))
    observation: str = Field(default="", sa_column=Column(Text))
    ok: bool = True
    duration_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
