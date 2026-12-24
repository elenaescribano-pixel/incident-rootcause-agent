"""FastAPI web viewer and JSON API. No login: everything is read-only in replay mode."""

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, col, select

from app.db import init_db, make_engine, seed_from_traces, store_run
from app.models import IncidentRow, RunRow, TraceStepRow
from app.settings import Settings, get_settings
from eval.metrics import compute

HERE = Path(__file__).parent
PHASES = ["plan", "inspect", "hypothesize", "verify", "report"]
METRIC_CARDS = [
    ("root_cause_accuracy", "Root-Cause Accuracy", "pct"),
    ("patch_pass_at_1", "Patch Pass@1", "pct"),
    ("avg_steps", "Avg Steps", "num"),
    ("avg_cost_usd", "Avg Cost", "usd"),
    ("refusal_calibration", "Refusal Calibration", "pct"),
]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        init_db(engine)
        seed_from_traces(engine, settings)
        yield
        engine.dispose()

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.filters["fmt"] = _fmt
    templates.env.filters["tojson_pretty"] = lambda v: json.dumps(v, indent=2)

    def get_session():
        with Session(engine) as session:
            yield session

    SessionDep = Annotated[Session, Depends(get_session)]

    def latest_runs(session: Session) -> dict[str, RunRow]:
        runs = session.exec(select(RunRow).order_by(col(RunRow.id))).all()
        return {r.incident_id: r for r in runs}

    def incident_or_404(session: Session, incident_id: str) -> IncidentRow:
        inc = session.get(IncidentRow, incident_id)
        if inc is None:
            raise HTTPException(status_code=404, detail=f"unknown incident {incident_id}")
        return inc

    def detail(session: Session, inc: IncidentRow) -> dict:
        run = latest_runs(session).get(inc.id)
        steps = []
        if run:
            steps = session.exec(
                select(TraceStepRow).where(TraceStepRow.run_id == run.id).order_by(col(TraceStepRow.index))
            ).all()
        return {
            "incident": inc.model_dump(),
            "run": None
            if run is None
            else {
                **run.model_dump(exclude={"created_at"}),
                "created_at": run.created_at.isoformat(),
                "steps": [s.model_dump(exclude={"id", "run_id"}) for s in steps],
            },
        }

    def metrics(session: Session) -> dict:
        runs = latest_runs(session)
        return compute([r.evaluation for r in runs.values() if r.evaluation])

    def summary(session: Session) -> list[dict]:
        runs = latest_runs(session)
        out = []
        for inc in session.exec(select(IncidentRow).order_by(col(IncidentRow.id))).all():
            r = runs.get(inc.id)
            out.append(
                {
                    "id": inc.id,
                    "title": inc.title,
                    "service": inc.service,
                    "severity": inc.severity,
                    "category": inc.category,
                    "answerable": inc.answerable,
                    "status": r.status if r else None,
                    "confidence": r.confidence if r else None,
                    "rca_correct": r.evaluation.get("rca_correct") if r else None,
                    "patch_pass": r.evaluation.get("patch_pass") if r else None,
                    "decision_correct": r.evaluation.get("decision_correct") if r else None,
                    "steps": r.evaluation.get("steps") if r else None,
                    "policy": r.policy if r else None,
                }
            )
        return out

    # ---- JSON API ------------------------------------------------------------
    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok", "mode": settings.mode}

    @app.get("/api/incidents")
    def api_incidents(session: SessionDep) -> list[dict]:
        return summary(session)

    @app.get("/api/incidents/{incident_id}")
    def api_incident(incident_id: str, session: SessionDep) -> dict:
        return detail(session, incident_or_404(session, incident_id))

    @app.get("/api/metrics")
    def api_metrics(session: SessionDep) -> dict:
        return metrics(session)

    @app.post("/api/incidents/{incident_id}/runs", status_code=201)
    def api_new_run(incident_id: str, session: SessionDep) -> dict:
        incident_or_404(session, incident_id)
        if settings.mode != "live":
            raise HTTPException(status_code=403, detail="Live runs are disabled (RCA_MODE=replay).")
        from agent.loop import run_agent
        from agent.policies.llm import LLMPolicy
        from benchmark.schema import get_incident
        from eval.run_eval import evaluate

        inc = get_incident(incident_id)
        run = run_agent(inc.id, inc.public_brief(), inc.repo_dir, LLMPolicy())
        row = store_run(session, inc.id, run.model_dump(mode="json"), evaluate(inc, run))
        session.commit()
        return {"run_id": row.id, "status": row.status}

    # ---- HTML viewer ---------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, session: SessionDep):
        runs = latest_runs(session)
        policy = next(iter(runs.values())).policy if runs else None
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "settings": settings,
                "incidents": summary(session),
                "metrics": metrics(session),
                "cards": METRIC_CARDS,
                "policy": policy,
            },
        )

    @app.get("/incidents/{incident_id}", response_class=HTMLResponse)
    def incident_page(incident_id: str, request: Request, session: SessionDep):
        data = detail(session, incident_or_404(session, incident_id))
        ids = [i.id for i in session.exec(select(IncidentRow).order_by(col(IncidentRow.id))).all()]
        pos = ids.index(incident_id)
        return templates.TemplateResponse(
            request,
            "incident.html",
            {
                "settings": settings,
                **data,
                "phases": PHASES,
                "prev_id": ids[pos - 1] if pos > 0 else None,
                "next_id": ids[pos + 1] if pos + 1 < len(ids) else None,
                "diff_lines": _diff_lines(data["run"]["report"].get("patch", "") if data["run"] else ""),
            },
        )

    @app.get("/about", response_class=HTMLResponse)
    def about(request: Request):
        return templates.TemplateResponse(request, "about.html", {"settings": settings})

    return app


def _fmt(value, kind: str = "num") -> str:
    if value is None:
        return "n/a"
    if kind == "pct":
        return f"{value * 100:.1f}%"
    if kind == "usd":
        return f"${value:.4f}"
    return f"{value:g}" if isinstance(value, float) else str(value)


def _diff_lines(patch: str) -> list[tuple[str, str]]:
    out = []
    for line in patch.splitlines():
        if line.startswith(("+++", "---")):
            kind = "file"
        elif line.startswith("@@"):
            kind = "hunk"
        elif line.startswith("+"):
            kind = "add"
        elif line.startswith("-"):
            kind = "del"
        else:
            kind = "ctx"
        out.append((kind, line))
    return out


app = create_app()
