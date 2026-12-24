"""Edits, unified diffs and a strict unified diff applier.

The agent proposes search/replace edits (robust for language models), and every
report ships the equivalent unified diff. The evaluator re-applies that diff with
`apply_unified_diff`, so a report only scores if its diff is real and applies cleanly.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from pathlib import Path


class PatchError(ValueError):
    pass


@dataclass(frozen=True)
class Edit:
    file: str
    old: str
    new: str


def apply_edits(files: dict[str, str], edits: list[Edit]) -> dict[str, str]:
    """Apply search/replace edits in order. Each `old` must match exactly once."""
    out = dict(files)
    for e in edits:
        if e.file not in out:
            raise PatchError(f"unknown file: {e.file}")
        count = out[e.file].count(e.old)
        if count != 1:
            raise PatchError(f"edit for {e.file} matched {count} times (must be exactly 1)")
        out[e.file] = out[e.file].replace(e.old, e.new, 1)
    return out


def make_unified_diff(before: dict[str, str], after: dict[str, str]) -> str:
    chunks = []
    for name in sorted(after):
        if before.get(name) == after[name]:
            continue
        chunks.extend(
            difflib.unified_diff(
                before.get(name, "").splitlines(keepends=True),
                after[name].splitlines(keepends=True),
                fromfile=f"a/{name}",
                tofile=f"b/{name}",
                n=2,
            )
        )
    return "".join(chunks)


def edits_to_diff(root: Path, edits: list[Edit]) -> str:
    names = {e.file for e in edits}
    before = {n: (root / n).read_text() for n in names if (root / n).is_file()}
    return make_unified_diff(before, apply_edits(before, edits))


_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _parse(diff: str) -> dict[str, list[tuple[int, list[str]]]]:
    files: dict[str, list[tuple[int, list[str]]]] = {}
    current: list | None = None
    lines = diff.splitlines(keepends=True)
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("--- "):
            target = lines[i + 1] if i + 1 < len(lines) else ""
            if not target.startswith("+++ "):
                raise PatchError("malformed diff header")
            name = target[4:].strip().split("\t")[0]
            name = name[2:] if name.startswith("b/") else name
            current = files.setdefault(name, [])
            i += 2
            continue
        m = _HUNK.match(line)
        if m:
            if current is None:
                raise PatchError("hunk before file header")
            current.append((int(m.group(1)), []))
        elif current is not None and current and line[:1] in (" ", "+", "-"):
            current[-1][1].append(line)
        elif line.startswith("\\"):
            pass
        i += 1
    return files


def apply_unified_diff(root: Path, diff: str) -> list[str]:
    """Apply a unified diff to files under `root`. Context must match exactly."""
    if not diff.strip():
        raise PatchError("empty diff")
    touched = []
    for name, hunks in _parse(diff).items():
        path = root / name
        if not path.resolve().is_relative_to(root.resolve()):
            raise PatchError(f"path escapes workspace: {name}")
        src = path.read_text().splitlines(keepends=True)
        out: list[str] = []
        cursor = 0
        for start, body in hunks:
            idx = max(start - 1, 0)
            if idx < cursor:
                raise PatchError("overlapping hunks")
            out.extend(src[cursor:idx])
            cursor = idx
            for line in body:
                tag, text = line[0], line[1:]
                if tag in (" ", "-"):
                    if cursor >= len(src) or src[cursor].rstrip("\r\n") != text.rstrip("\r\n"):
                        raise PatchError(f"context mismatch in {name} near line {cursor + 1}")
                    if tag == " ":
                        out.append(src[cursor])
                    cursor += 1
                else:
                    out.append(text if text.endswith("\n") else text + "\n")
        out.extend(src[cursor:])
        path.write_text("".join(out))
        touched.append(name)
    return touched
