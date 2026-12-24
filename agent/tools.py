"""The four structured tools the agent can call. All operate on a sandboxed copy."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from agent.patching import Edit, PatchError, edits_to_diff
from agent.retrieval import BM25Index
from agent.sandbox import PytestResult, Workspace

MAX_SLICE_LINES = 150

TOOL_SPECS: list[dict] = [
    {
        "name": "list_files",
        "description": "List source files in the repository with their line counts.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "search_code",
        "description": "BM25 code search over function-level chunks. Returns file, line range, "
        "score and a short preview for the top k chunks.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keywords, identifiers or error text."},
                "k": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_slice",
        "description": f"Read lines [start, end] (1-indexed, inclusive, at most {MAX_SLICE_LINES} "
        "lines) of a file, prefixed with line numbers.",
        "input_schema": {
            "type": "object",
            "properties": {
                "file": {"type": "string"},
                "start": {"type": "integer", "minimum": 1},
                "end": {"type": "integer", "minimum": 1},
            },
            "required": ["file", "start", "end"],
        },
    },
    {
        "name": "run_pytest",
        "description": "Run the repository's test suite in a fresh sandbox copy. Optionally apply "
        "search/replace edits first (each `old` must match exactly once). The repository itself "
        "is never modified.",
        "input_schema": {
            "type": "object",
            "properties": {
                "edits": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "file": {"type": "string"},
                            "old": {"type": "string"},
                            "new": {"type": "string"},
                        },
                        "required": ["file", "old", "new"],
                    },
                }
            },
            "required": [],
        },
    },
]


class ToolError(Exception):
    pass


class Toolbox:
    def __init__(self, repo_dir: Path) -> None:
        self.repo_dir = repo_dir
        self.workspace = Workspace(repo_dir)
        self.files = self.workspace.files()
        self.index = BM25Index({k: v for k, v in self.files.items() if not k.startswith("tests/")})
        self.files_read: set[str] = set()
        self.search_log: list[list[str]] = []
        self._pytest_cache: dict[str, PytestResult] = {}

    def close(self) -> None:
        self.workspace.close()

    # -- tools ---------------------------------------------------------------
    def list_files(self) -> dict:
        return {"files": [{"path": p, "lines": t.count("\n") + 1} for p, t in self.files.items()]}

    def search_code(self, query: str, k: int = 5) -> dict:
        hits = self.index.search(query, k=max(1, min(int(k), 10)))
        self.search_log.append([c.file for c, _ in hits])
        return {
            "results": [
                {
                    "file": c.file,
                    "start": c.start,
                    "end": c.end,
                    "symbol": c.name,
                    "score": round(s, 3),
                    "preview": "\n".join(c.text.splitlines()[:4]),
                }
                for c, s in hits
            ]
        }

    def read_slice(self, file: str, start: int, end: int) -> dict:
        if file not in self.files:
            raise ToolError(f"no such file: {file}")
        lines = self.files[file].splitlines()
        start = max(1, int(start))
        end = min(len(lines), int(end), start + MAX_SLICE_LINES - 1)
        self.files_read.add(file)
        body = "\n".join(f"{i:>4} | {lines[i - 1]}" for i in range(start, end + 1))
        return {"file": file, "start": start, "end": end, "total_lines": len(lines), "text": body}

    def run_pytest(self, edits: list[dict] | None = None) -> dict:
        parsed = [Edit(**e) for e in (edits or [])]
        key = hashlib.sha256(json.dumps(edits or [], sort_keys=True).encode()).hexdigest()
        cached = key in self._pytest_cache
        if not cached:
            with Workspace(self.workspace.root) as scratch:
                try:
                    scratch.apply_edits(parsed)
                except PatchError as exc:
                    raise ToolError(str(exc)) from exc
                self._pytest_cache[key] = scratch.run_pytest()
        result = self._pytest_cache[key].to_dict() | {"cached": cached}
        if parsed:
            result["diff"] = edits_to_diff(self.workspace.root, parsed)
        return result

    # -- dispatch ------------------------------------------------------------
    def call(self, name: str, args: dict) -> dict:
        fn = {
            "list_files": self.list_files,
            "search_code": self.search_code,
            "read_slice": self.read_slice,
            "run_pytest": self.run_pytest,
        }.get(name)
        if fn is None:
            raise ToolError(f"unknown tool: {name}")
        clean = {k: v for k, v in args.items() if k not in ("phase", "thought")}
        try:
            return fn(**clean)
        except TypeError as exc:
            raise ToolError(f"bad arguments for {name}: {exc}") from exc
