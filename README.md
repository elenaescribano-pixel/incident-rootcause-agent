# Incident Root-Cause Agent

[![CI](https://github.com/elenaescribano-pixel/incident-rootcause-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/elenaescribano-pixel/incident-rootcause-agent/actions/workflows/ci.yml)

An agent that takes a production incident (issue report plus stack trace) and a failing Python
codebase, finds the root cause, proposes a minimal unified diff, verifies it against the tests, and
reports **insufficient evidence** when it cannot verify a fix. It is scored on a curated benchmark of 20
backend incidents with hidden verification tests.

```mermaid
flowchart LR
    I[Issue report + stack trace] --> P[Plan]
    P --> N[Inspect<br/>list_files / search_code / read_slice / run_pytest]
    N --> H[Hypothesize<br/>root cause + minimal patch]
    H --> V[Verify<br/>run_pytest on a sandbox copy]
    V -- refuted --> H
    V --> G{Calibration gate<br/>reproduced? fixed? confidence >= 0.5}
    G -- yes --> R[Report: file, lines, cause, diff, confidence]
    G -- no --> X[Report: insufficient evidence + missing evidence]
    R & X --> E[Evaluator: apply diff, run hidden tests, score]
```

## Results (deterministic baseline, reproducible in CI)

| Metric | Value | Definition |
|---|---|---|
| Root-Cause Accuracy | **66.7%** (12/18) | right file, lines within 2 of ground truth |
| Patch Pass@1 | **66.7%** (12/18) | single submitted diff passes hidden tests |
| Refusal Calibration | **100%** | mean of refusal recall (2/2) and selective accuracy (12/12) |
| Hallucinated fixes | **0%** | patches shipped for unanswerable incidents |
| Coverage | 60% | incidents answered rather than refused |
| Avg Steps / Avg Cost | 8.2 / $0.00 | tool calls per incident / API spend |
| Retrieval hit@3 / MRR | 94.4% / 0.90 | BM25 ranks the faulty file in the top 3 |

The baseline is static analysis plus test verification. It solves pattern bugs (off-by-one slices,
missing `await`, SQL string building, renamed keys, naive datetimes) and refuses the six semantic bugs
(lost update race, rate-limit boundary, stale cache, timestamp ranges, CORS headers, unit mismatch)
instead of guessing. Those six are the target for the live LLM policy. See
[`docs/case_study.md`](docs/case_study.md) for the full analysis.

## Quickstart

```bash
uv sync --all-extras                      # Python 3.12, locked dependencies
uv run pytest -n auto                     # benchmark integrity, agent, API and CORS tests
uv run uvicorn app.main:app --reload      # viewer at http://localhost:8000
```

Re-run the evaluation and regenerate `data/eval_traces.json`:

```bash
uv run python -m eval.run_eval                             # deterministic replay baseline
RCA_MODE=live ANTHROPIC_API_KEY=... uv run python -m eval.run_eval --policy llm
```

Docker (non-root image): `docker compose up --build` for SQLite, or
`docker compose --profile postgres up --build` for PostgreSQL on port 8001.

## Execution modes

- **Replay** (default): the viewer and CI read committed traces, so all 20 runs and their metrics are inspectable with zero API keys.
- **Live** (`RCA_MODE=live`): the LLM policy runs a tool-use loop through the same tools, trace format and calibration gate. `POST /api/incidents/{id}/runs` stores a new run.

## Project layout

| Path | Contents |
|---|---|
| `benchmark/incidents/` | 20 incidents: buggy repo, issue, stack trace, hidden test, reference fix |
| `agent/` | tools, BM25 retrieval, sandbox, loop, calibration gate, policies |
| `eval/` | runner, metrics, replay regression check |
| `app/` | FastAPI + SQLModel viewer and JSON API (`/api/incidents`, `/api/metrics`, `/docs`) |
| `tests/` | integrity of every incident, agent behaviour, API, CORS, replay consistency |

## Design choices

- **Patches are verified twice**: the agent tests its hypothesis, then an independent gate re-runs the tests before the report is accepted. The evaluator re-applies the unified diff and runs tests the agent never saw.
- **Refusal is scored, not just allowed**: refusing everything or answering everything both cap Refusal Calibration at 0.5.
- **Every step is traced** with its phase, thought, tool arguments, observation, tokens and cost.

MIT License.
