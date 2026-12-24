"""Isolated workspaces: copy an incident repo to a temp dir and run pytest there."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from agent.patching import Edit, apply_edits, apply_unified_diff

MAX_OUTPUT_CHARS = 4000
_SUMMARY = re.compile(r"(\d+) (passed|failed|error|errors)")


@dataclass
class PytestResult:
    exit_code: int
    passed: int = 0
    failed: int = 0
    errors: int = 0
    failing_tests: list[str] = field(default_factory=list)
    output: str = ""
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and self.failed == 0 and self.errors == 0

    def to_dict(self) -> dict:
        return asdict(self) | {"ok": self.ok}


def _parse(output: str, exit_code: int) -> PytestResult:
    res = PytestResult(exit_code=exit_code)
    tail = output.strip().splitlines()[-1] if output.strip() else ""
    for n, kind in _SUMMARY.findall(tail):
        if kind == "passed":
            res.passed = int(n)
        elif kind == "failed":
            res.failed = int(n)
        else:
            res.errors = int(n)
    # Strip timings and object addresses so replay traces are byte-for-byte reproducible.
    output = re.sub(r" in \d+(?:\.\d+)?s\b", "", output)
    output = re.sub(r" at 0x[0-9a-f]+>", ">", output)
    # Frames inside the interpreter or installed packages differ by OS and patch release.
    output = re.sub(
        r"^\S*/python3\.\d+/(?:site-packages/)?(\S+?):\d+: in ", r"<lib>/\1: in ", output, flags=re.M
    )
    res.failing_tests = re.findall(r"^(?:FAILED|ERROR) (\S+)", output, flags=re.M)
    if len(output) > MAX_OUTPUT_CHARS:
        output = output[:1500] + "\n...[truncated]...\n" + output[-2400:]
    res.output = output
    return res


class Workspace:
    """A throwaway copy of an incident repository."""

    def __init__(self, repo_dir: Path) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="rca-")
        self.root = Path(self._tmp.name) / "repo"
        shutil.copytree(repo_dir, self.root, ignore=shutil.ignore_patterns("__pycache__"))

    def __enter__(self) -> Workspace:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self._tmp.cleanup()

    def files(self) -> dict[str, str]:
        return {
            p.relative_to(self.root).as_posix(): p.read_text()
            for p in sorted(self.root.rglob("*.py"))
            if "__pycache__" not in p.parts
        }

    def apply_edits(self, edits: list[Edit]) -> None:
        names = {e.file for e in edits}
        current = {n: (self.root / n).read_text() for n in names if (self.root / n).is_file()}
        for name, text in apply_edits(current, edits).items():
            (self.root / name).write_text(text)

    def apply_diff(self, diff: str) -> list[str]:
        return apply_unified_diff(self.root, diff)

    def add_tests(self, tests_dir: Path, prefix: str = "test_hidden_") -> None:
        dest = self.root / "tests"
        dest.mkdir(exist_ok=True)
        for src in tests_dir.glob("test_*.py"):
            shutil.copy(src, dest / f"{prefix}{src.name.removeprefix('test_')}")

    def run_pytest(self, target: str = "tests", timeout: int = 60) -> PytestResult:
        # pytest stops truncating assertion output when it sees CI variables; drop them so
        # the agent observes the same text on a laptop and on a CI runner.
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("PYTEST_") and k not in {"CI", "GITHUB_ACTIONS", "BUILD_NUMBER"}
        }
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        # pytest sizes separator lines to the terminal width; pin it so traces match anywhere.
        env["COLUMNS"] = "80"
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            target,
            "-q",
            "--tb=short",
            "-p",
            "no:cacheprovider",
            "-p",
            "no:warnings",
            "-rfE",
            "--color=no",
        ]
        try:
            proc = subprocess.run(
                cmd, cwd=self.root, env=env, capture_output=True, text=True, timeout=timeout
            )
        except subprocess.TimeoutExpired as exc:
            out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            return PytestResult(exit_code=-1, output=out + "\n[timeout]", timed_out=True)
        return _parse(proc.stdout + proc.stderr, proc.returncode)
