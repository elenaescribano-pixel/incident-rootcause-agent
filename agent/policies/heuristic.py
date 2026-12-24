"""Deterministic baseline policy: signal extraction + retrieval + lint-style
detectors + test verification. Needs no API key and produces identical traces on
every run, which makes it the replay baseline and the CI regression check."""

from __future__ import annotations

import re

from agent.policies.base import Action, Policy, PolicyGen, Proposal
from agent.policies.detectors import CATEGORY_KEYWORDS, Candidate, Context, detect

_TRACE_FRAME = re.compile(r'File "([^"]+)", line (\d+)')
_TB_FRAME = re.compile(r"^([\w/]+\.py):(\d+): in ", re.M)
_EXC = re.compile(r"^(\w+(?:Error|Exception|Warning)): (.+)$", re.M)
MAX_FILES_TO_READ = 5
MAX_PATCH_ATTEMPTS = 3


def _strip_numbers(text: str) -> str:
    return "\n".join(line.split(" | ", 1)[1] if " | " in line else "" for line in text.splitlines()) + "\n"


class HeuristicPolicy(Policy):
    name = "heuristic-baseline"
    model = None

    def run(self, brief: str) -> PolicyGen:
        exceptions = _EXC.findall(brief)
        frames = [(f, int(n)) for f, n in _TRACE_FRAME.findall(brief)]
        yield Action(
            "plan",
            (
                "Plan: (1) reproduce with the visible tests, (2) localise with stack frames and BM25 "
                "retrieval, (3) read candidate files, (4) generate hypotheses with bug-pattern detectors, "
                "(5) verify each candidate patch against the tests, (6) refuse if nothing verifies. "
                f"Signals in report: {len(frames)} stack frame(s), exceptions: "
                f"{', '.join(e for e, _ in exceptions) or 'none'}."
            ),
        )

        obs = yield Action("inspect", "List repository files to learn the layout.", "list_files")
        sizes = {f["path"]: f["lines"] for f in obs.data.get("files", [])}

        obs = yield Action(
            "inspect",
            "Run the visible test suite to check whether the reported behaviour reproduces.",
            "run_pytest",
        )
        baseline = obs.data
        reproduced = not baseline.get("ok", True)
        test_out = baseline.get("output", "")
        tb_frames = [(f, int(n)) for f, n in _TB_FRAME.findall(test_out) if not f.startswith("tests/")]
        repo_frames = [(f, n) for f, n in frames + tb_frames if f in sizes]

        query = " ".join(
            [
                brief,
                " ".join(baseline.get("failing_tests", [])),
                " ".join(m for _, m in _EXC.findall(test_out)),
            ]
        )
        obs = yield Action(
            "inspect",
            "Retrieve the code chunks most related to the issue text, "
            "exception messages and failing test names.",
            "search_code",
            {"query": query[:2000], "k": 6},
        )
        hits = obs.data.get("results", [])
        hit_files = list(dict.fromkeys(h["file"] for h in hits))

        to_read = list(dict.fromkeys([f for f, _ in repo_frames] + hit_files))[:MAX_FILES_TO_READ]
        texts: dict[str, str] = {}
        for f in to_read:
            why = "appears in a stack frame" if f in dict(repo_frames) else "ranked by retrieval"
            obs = yield Action(
                "inspect",
                f"Read {f} ({why}).",
                "read_slice",
                {"file": f, "start": 1, "end": sizes.get(f, 150)},
            )
            if obs.ok:
                texts[f] = _strip_numbers(obs.data["text"])

        if not reproduced and not repo_frames:
            yield Action(
                "hypothesize",
                "No failing test reproduces the report and no stack frame "
                "points into this repository, so no hypothesis can be "
                "verified. Refusing instead of guessing.",
            )
            return Proposal(
                status="insufficient_evidence",
                confidence=0.1,
                root_cause="The reported behaviour cannot be reproduced from the repository, and the "
                "available logs point outside it.",
                missing_evidence=[
                    "a failing reproduction or concrete example input",
                    "logs or traces from the component that emits the error",
                ],
            )

        ctx = Context(texts=texts, evidence_text=brief + "\n" + test_out)
        candidates = detect(ctx)
        lowered = brief.lower()
        for c in candidates:
            c.score = c.prior
            if any(f == c.file and abs(n - c.line) <= 3 for f, n in repo_frames):
                c.score += 0.3
                c.signals.append("matches a stack frame")
            if hit_files and c.file == hit_files[0]:
                c.score += 0.15
                c.signals.append("top retrieval hit")
            if any(k in lowered for k in CATEGORY_KEYWORDS.get(c.category, [])):
                c.score += 0.1
                c.signals.append("issue wording matches category")
        candidates.sort(key=lambda c: (-c.score, c.file, c.line))

        summary = "; ".join(f"{c.detector}@{c.file}:{c.line} ({c.score:.2f})" for c in candidates[:5])
        yield Action("hypothesize", f"{len(candidates)} candidate(s) from detectors: {summary or 'none'}.")

        if not candidates:
            best = (
                repo_frames[0]
                if repo_frames
                else ((hits[0]["file"], hits[0]["start"]) if hits else (None, None))
            )
            return Proposal(
                status="insufficient_evidence",
                confidence=0.2,
                file=best[0],
                lines=(best[1], best[1]) if best[1] else None,
                root_cause="The failure reproduces, but no known bug pattern matched the inspected "
                "code. The root cause is likely semantic and needs deeper reasoning.",
                evidence=[f"visible tests: {baseline.get('failed', 0)} failing"],
                missing_evidence=["a hypothesis that can be verified by a passing test run"],
            )

        tried: list[Candidate] = []
        for cand in candidates[:MAX_PATCH_ATTEMPTS]:
            obs = yield Action(
                "verify",
                f"Hypothesis: {cand.rationale} Apply the minimal patch at "
                f"{cand.file}:{cand.line} and re-run the tests.",
                "run_pytest",
                {"edits": cand.edits},
            )
            tried.append(cand)
            if obs.ok and obs.data.get("ok"):
                conf = (
                    0.6
                    + (0.15 if "matches a stack frame" in cand.signals else 0.0)
                    + (0.1 if "top retrieval hit" in cand.signals else 0.0)
                    + (0.1 if reproduced else 0.0)
                )
                return Proposal(
                    status="diagnosed",
                    confidence=min(conf, 0.95),
                    file=cand.file,
                    lines=(cand.line, cand.line),
                    category=cand.category,
                    root_cause=cand.rationale,
                    edits=cand.edits,
                    evidence=[
                        f"detector {cand.detector}",
                        *cand.signals,
                        f"tests: {baseline.get('failed', 0)} failing before, all passing after",
                    ],
                )
        return Proposal(
            status="insufficient_evidence",
            confidence=0.25,
            file=tried[0].file,
            lines=(tried[0].line, tried[0].line),
            category=tried[0].category,
            root_cause="Candidate patches were tried but none made the failing tests pass.",
            missing_evidence=["a verified patch"],
        )
