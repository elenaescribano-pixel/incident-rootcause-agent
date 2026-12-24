"""Incident manifest model and loader for the benchmark suite."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

INCIDENTS_DIR = Path(__file__).parent / "incidents"

CATEGORIES = (
    "off_by_one",
    "async_concurrency",
    "sql_query",
    "schema_mismatch",
    "cors_config",
    "env_config",
    "mutable_state",
    "timezone",
    "stale_cache",
    "insufficient_evidence",
)


class GroundTruth(BaseModel):
    file: str | None = None
    anchor: str | None = None
    explanation: str
    lines: tuple[int, int] | None = None


class Edit(BaseModel):
    file: str
    old: str
    new: str


class Incident(BaseModel):
    id: str
    title: str
    service: str
    severity: str
    category: str
    answerable: bool
    issue: str
    stacktrace: str = ""
    ground_truth: GroundTruth
    path: Path = Field(exclude=True)
    gold_fix: list[Edit] = Field(default_factory=list, exclude=True)

    @property
    def repo_dir(self) -> Path:
        return self.path / "repo"

    @property
    def hidden_dir(self) -> Path:
        return self.path / "hidden"

    @property
    def slug(self) -> str:
        return self.path.name

    def public_brief(self) -> str:
        """The only incident information the agent is allowed to see."""
        parts = [f"Incident {self.id}: {self.title}", f"Service: {self.service}", "", self.issue]
        if self.stacktrace.strip():
            parts += ["Stack trace / logs:", self.stacktrace]
        return "\n".join(parts).strip()


def _locate_anchor(repo: Path, gt: GroundTruth) -> tuple[int, int] | None:
    if not gt.file or not gt.anchor:
        return None
    text = (repo / gt.file).read_text()
    idx = text.find(gt.anchor)
    if idx < 0:
        raise ValueError(f"anchor not found in {gt.file}: {gt.anchor!r}")
    start = text.count("\n", 0, idx) + 1
    end = start + gt.anchor.count("\n")
    return (start, end)


def load_incident(path: Path) -> Incident:
    data = yaml.safe_load((path / "incident.yaml").read_text())
    gold_path = path / "gold_fix.yaml"
    gold = yaml.safe_load(gold_path.read_text()) if gold_path.exists() else []
    incident = Incident(**data, path=path, gold_fix=[Edit(**e) for e in gold or []])
    incident.ground_truth.lines = _locate_anchor(incident.repo_dir, incident.ground_truth)
    return incident


@lru_cache(maxsize=1)
def load_all() -> tuple[Incident, ...]:
    dirs = sorted(p for p in INCIDENTS_DIR.iterdir() if (p / "incident.yaml").exists())
    return tuple(load_incident(p) for p in dirs)


def get_incident(incident_id: str) -> Incident:
    for inc in load_all():
        if inc.id == incident_id:
            return inc
    raise KeyError(incident_id)
