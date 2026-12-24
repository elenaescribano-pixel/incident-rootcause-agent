"""Engine, session dependency and seeding from the replay file."""

from __future__ import annotations

import json
from collections.abc import Iterator

from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, create_engine, delete, select

from app.models import IncidentRow, RunRow, TraceStepRow
from app.settings import Settings


def make_engine(settings: Settings) -> Engine:
    url = settings.database_url
    kwargs: dict = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if url.startswith("sqlite:///") and ":memory:" not in url:
            from pathlib import Path

            Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(url, **kwargs)


def init_db(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)


def session_scope(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def store_run(session: Session, incident_id: str, run: dict, evaluation: dict) -> RunRow:
    row = RunRow(
        incident_id=incident_id,
        policy=run["policy"],
        model=run.get("model"),
        status=run["report"]["status"],
        confidence=run["report"]["confidence"],
        report=run["report"],
        evaluation=evaluation,
        retrieval=run.get("retrieval", []),
    )
    session.add(row)
    session.flush()
    for s in run["steps"]:
        session.add(TraceStepRow(run_id=row.id, **s))
    return row


def seed_from_traces(engine: Engine, settings: Settings) -> int:
    """Load incidents and replay runs. Idempotent: replaces previously seeded data."""
    data = json.loads(settings.traces_path.read_text())
    with Session(engine) as session:
        if not settings.reseed_on_start and session.exec(select(RunRow)).first():
            return 0
        session.exec(delete(TraceStepRow))
        session.exec(delete(RunRow))
        session.exec(delete(IncidentRow))
        for rec in data["runs"]:
            session.add(IncidentRow(**rec["incident"]))
        session.flush()
        for rec in data["runs"]:
            store_run(session, rec["incident"]["id"], rec["run"], rec["evaluation"])
        session.commit()
    return len(data["runs"])
