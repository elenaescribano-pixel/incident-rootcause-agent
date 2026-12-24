# Case study: an evaluated root-cause agent for backend incidents

## 1. Problem

On-call engineers spend most of an incident localising the fault, not writing the fix. A useful
assistant must do three things well: find the right lines, propose a change small enough to review,
and say clearly when it does not know. The third point matters most in production: a confident but
wrong patch costs more than an honest "insufficient evidence".

This project builds that assistant as an agent loop and, more importantly, a benchmark that measures
all three abilities separately.

## 2. Benchmark design

Each of the 20 incidents in `benchmark/incidents/` contains:

| Artifact | Visible to agent | Purpose |
|---|---|---|
| `incident.yaml` issue + stack trace | yes | what an on-call engineer would receive |
| `repo/` small failing codebase | yes, via tools only | realistic module layout with distractor code |
| `repo/tests/` reproduction test | yes | the failing evidence |
| `hidden/test_verify.py` | **no** | stronger checks: edge cases, regressions, security |
| `gold_fix.yaml` + ground truth anchor | **no** | scoring and benchmark integrity |

Categories: off-by-one (3), async concurrency (3), SQL query (3), schema mismatch (2), CORS (2),
environment config (2), mutable shared state (1), timezone (1), stale cache (1), and two incidents
whose cause lies outside the repository, where the only correct answer is a refusal.

The benchmark is tested like code (`tests/test_benchmark_integrity.py`): every answerable incident must
fail its visible and hidden tests before the reference fix and pass both after it, applied through
the same unified-diff path the agent uses. Stack-trace line numbers are checked against the source,
and ground-truth lines come from a text anchor rather than hand-counted numbers, so editing a repo
cannot silently corrupt the labels.

Hidden tests reward fixes over test-gaming. For example, INC-007 checks that an injection payload
returns no rows, so escaping the apostrophe is not enough; the query must use bound parameters.

## 3. Agent design

**Loop.** Plan, Inspect, Hypothesize, Verify. Policies are Python generators that yield actions and
receive observations, so the loop owns tool execution, tracing, the step budget (24) and calibration.
Swapping the deterministic policy for the LLM policy changes nothing else, which keeps the
comparison fair.

**Tools.** `list_files`, `search_code`, `read_slice`, `run_pytest`. Every tool works on a temporary
copy; `run_pytest` takes optional search/replace edits and applies them to a fresh scratch copy, so
the agent can test any number of hypotheses without corrupting its workspace. Edits are converted to
a unified diff, which is what the report ships.

**Retrieval.** BM25 over AST-level chunks (one chunk per function or class) with identifiers split on
snake_case and camelCase. Function-level chunks mean a hit points at a whole unit of logic, and the
split lets "timeout" match `http_timeout_ms`. Test files are excluded from the index so the agent
looks at product code. The first query achieves hit@3 of 94.4% and precision@3 of 74.1%.

**Calibration gate.** The policy's self-reported confidence is capped by evidence: 0.30 without a
failing reproduction, 0.20 if the patch does not fix the tests, 0.10 if it does not apply. Below 0.50
the report becomes "insufficient evidence", ships no patch, and lists what evidence is missing. The
gate re-runs the tests itself, so an overconfident model cannot talk its way past it (covered by
`test_llm_overconfident_unverified_fix_is_downgraded`).

**Two policies.**
- *Deterministic baseline*: signal extraction (exceptions, stack frames, pytest traceback frames),
  BM25 retrieval, then twelve lint-style detectors (several mirror known Ruff and Pylint rules such as
  mutable default arguments, dangling tasks, SQL string building, naive datetimes and non-string
  environment defaults). Candidates are ranked by stack-frame proximity, retrieval rank and issue
  wording, and at most three are verified.
- *Live LLM*: a manual tool-use loop on the Messages API. Every tool schema requires `phase` and
  `thought`, so the trace shows the model's reasoning for each call. It ends by calling
  `submit_report`; token usage and cost are recorded per step.

## 4. Results

Deterministic baseline, all 20 incidents (from `data/eval_traces.json`):

| Category | Incidents | Correct decision |
|---|---|---|
| schema mismatch, mutable state, timezone | 4 | 4 |
| off-by-one, async concurrency, SQL query | 9 | 6 |
| CORS, environment config | 4 | 2 |
| stale cache | 1 | 0 |
| insufficient evidence (refusal expected) | 2 | 2 |

Headline: Root-Cause Accuracy 66.7%, Patch Pass@1 66.7%, selective accuracy 100% at 60% coverage,
0% hallucinated fixes, 8.2 steps per incident, Brier score 0.114.

Every diagnosis the baseline shipped also passed the hidden tests, and it never patched an
unanswerable incident. Its six misses are all refusals, not wrong fixes:

| Incident | Why pattern matching fails |
|---|---|
| INC-003 rate-limit boundary | `>` vs `>=` is only wrong relative to the business rule |
| INC-004 lost update race | requires reasoning about interleaving at an `await` |
| INC-008 date range | the code says `<=`; the bug is string comparison of timestamps vs dates |
| INC-012 stale cache | the bug is a missing call in a different function |
| INC-014 CORS header | the configuration is valid, just incomplete for bearer tokens |
| INC-016 unit mismatch | needs to connect a `_ms` config name with a docstring saying seconds |

These are exactly the cases where a language model should add value, and the benchmark isolates them.

## 5. Metric choices

- **Pass@1, not Pass@k**: on-call engineers review one patch. The diff is re-applied from text, so a
  report scores only if its diff is real.
- **Refusal Calibration** = mean(refusal recall on unanswerable, selective accuracy on answered).
  Always refusing scores 0.5; always answering scores at most 0.5. Both degenerate strategies are
  tested in `tests/test_calibration_and_metrics.py`.
- **Coverage and false refusals are reported separately**, so a conservative agent cannot hide behind a
  perfect calibration score. The baseline's 33% false refusal rate is its main weakness.

## 6. Engineering

uv with a lockfile, FastAPI and SQLModel (SQLite by default, PostgreSQL via `RCA_DATABASE_URL`),
pytest with `TestClient` and CORS tests, GitHub Actions (lint, tests, replay regression check, Docker
build and non-root smoke test), and a non-root Docker image. Sandbox output is normalised (timings,
object addresses) so a fresh baseline run reproduces the committed traces byte for byte, which is what
CI checks.

## 7. Limitations and next steps

- Twenty small repositories cannot represent large codebases; retrieval will matter more at scale.
- The sandbox isolates the file system, not the network or CPU; a container per run is the next step.
- Run the live policy across models and efforts, compare accuracy against cost per incident, and
  commit those traces alongside the baseline.
- Add incidents with multi-file fixes and flaky reproductions to stress the verification step.
