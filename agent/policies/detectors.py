"""Generic bug-pattern detectors used by the deterministic baseline policy.

Each detector is a lint-style rule (several mirror well known Ruff/Pylint checks)
that proposes a candidate location and a minimal search/replace patch. Detectors only
see files the agent has actually read, and a candidate is never trusted until its
patch makes the failing tests pass. Nothing here is keyed to a specific incident.
"""

from __future__ import annotations

import ast
import difflib
import re
from dataclasses import dataclass, field


@dataclass
class Candidate:
    file: str
    line: int
    category: str
    detector: str
    rationale: str
    edits: list[dict]
    prior: float
    score: float = 0.0
    signals: list[str] = field(default_factory=list)


@dataclass
class Context:
    texts: dict[str, str]
    evidence_text: str  # issue + stack trace + failing test output


def _line_edit(file: str, text: str, line: int, old_sub: str, new_sub: str) -> list[dict] | None:
    lines = text.splitlines()
    target = lines[line - 1]
    if old_sub not in target:
        return None
    new_line = target.replace(old_sub, new_sub, 1)
    old, new = target, new_line
    lo = line - 1
    while text.count(old) != 1 and lo > 0:  # widen with context until unique
        lo -= 1
        old, new = lines[lo] + "\n" + old, lines[lo] + "\n" + new
    return [{"file": file, "old": old, "new": new}] if text.count(old) == 1 else None


def _parse(text: str) -> ast.Module | None:
    try:
        return ast.parse(text)
    except SyntaxError:
        return None


# --- off by one -------------------------------------------------------------
_SLICE = re.compile(r"\[([^\[\]:]*):([^\[\]:]+?)\s*-\s*1\]")
_RANGE = re.compile(r"range\([^()]*?(len\([\w.]+\)\s*-\s*1)")


def slice_upper_minus_one(file: str, text: str, ctx: Context) -> list[Candidate]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        for m in _SLICE.finditer(line):
            fixed = f"[{m.group(1)}:{m.group(2).strip()}]"
            edits = _line_edit(file, text, i, m.group(0), fixed)
            if edits:
                out.append(
                    Candidate(
                        file,
                        i,
                        "off_by_one",
                        "slice-upper-minus-one",
                        "Slice end is already exclusive; subtracting 1 drops the last element.",
                        edits,
                        0.55,
                    )
                )
    return out


def range_len_minus_one(file: str, text: str, ctx: Context) -> list[Candidate]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        m = _RANGE.search(line)
        if m:
            expr = m.group(1)
            edits = _line_edit(file, text, i, expr, re.sub(r"\s*-\s*1$", "", expr))
            if edits:
                out.append(
                    Candidate(
                        file,
                        i,
                        "off_by_one",
                        "range-len-minus-one",
                        "range() stop is exclusive; len(x) - 1 skips the final element(s).",
                        edits,
                        0.5,
                    )
                )
    return out


# --- async ------------------------------------------------------------------
def _async_names(ctx: Context) -> set[str]:
    names = set()
    for text in ctx.texts.values():
        tree = _parse(text)
        if tree:
            names |= {n.name for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)}
    return names


def unawaited_coroutine(file: str, text: str, ctx: Context) -> list[Candidate]:
    tree = _parse(text)
    if not tree:
        return []
    coros = _async_names(ctx)
    out = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)]:
        parents = {c: p for p in ast.walk(fn) for c in ast.iter_child_nodes(p)}
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in coros):
                continue
            parent = parents.get(node)
            if isinstance(parent, (ast.Await, ast.Call, ast.Return)):
                continue  # awaited, passed to gather/create_task, or returned
            seg = ast.get_source_segment(text, node)
            edits = _line_edit(file, text, node.lineno, seg, f"await {seg}") if seg else None
            if edits:
                out.append(
                    Candidate(
                        file,
                        node.lineno,
                        "async_concurrency",
                        "unawaited-coroutine",
                        f"Coroutine function {node.func.id}() is called without await, so "
                        "the caller receives a coroutine object.",
                        edits,
                        0.6,
                    )
                )
    return out


def dangling_task(file: str, text: str, ctx: Context) -> list[Candidate]:
    tree = _parse(text)
    if not tree:
        return []
    out = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)]:
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)):
                continue
            call = node.value
            name = ast.unparse(call.func)
            if name.split(".")[-1] not in ("create_task", "ensure_future") or not call.args:
                continue
            seg = ast.get_source_segment(text, call)
            inner = ast.get_source_segment(text, call.args[0])
            edits = _line_edit(file, text, node.lineno, seg, f"await {inner}") if seg else None
            if edits:
                out.append(
                    Candidate(
                        file,
                        node.lineno,
                        "async_concurrency",
                        "dangling-task",
                        "Fire-and-forget task with no reference is never awaited and can be "
                        "cancelled or garbage collected before it runs.",
                        edits,
                        0.5,
                    )
                )
    return out


# --- SQL --------------------------------------------------------------------
def sql_fstring(file: str, text: str, ctx: Context) -> list[Candidate]:
    tree = _parse(text)
    if not tree:
        return []
    out = []
    for call in [n for n in ast.walk(tree) if isinstance(n, ast.Call)]:
        if not (isinstance(call.func, ast.Attribute) and call.func.attr in ("execute", "executemany")):
            continue
        if len(call.args) != 1 or not isinstance(call.args[0], ast.JoinedStr):
            continue
        fstr = call.args[0]
        sql, params = "", []
        for part in fstr.values:
            if isinstance(part, ast.Constant):
                sql += str(part.value)
            elif isinstance(part, ast.FormattedValue):
                sql += "?"
                params.append(ast.unparse(part.value))
        sql = re.sub(r"'\?'", "?", sql)
        seg = ast.get_source_segment(text, fstr)
        new = f'"{sql}", ({", ".join(params)},)'
        if seg and text.count(seg) == 1:
            out.append(
                Candidate(
                    file,
                    fstr.lineno,
                    "sql_query",
                    "sql-string-interpolation",
                    "SQL built with an f-string: breaks on quotes and allows injection. "
                    "Use bound parameters.",
                    [{"file": file, "old": seg, "new": new}],
                    0.6,
                )
            )
    return out


_DML = re.compile(r"^\s*(INSERT|UPDATE|DELETE)\b", re.I)


def dml_without_commit(file: str, text: str, ctx: Context) -> list[Candidate]:
    tree = _parse(text)
    if not tree:
        return []
    lines = text.splitlines()
    out = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
        if any(c.func.attr == "commit" for c in calls):
            continue
        params = {a.arg for a in fn.args.args}
        for c in calls:
            if (
                c.func.attr == "execute"
                and c.args
                and isinstance(c.args[0], ast.Constant)
                and isinstance(c.args[0].value, str)
                and _DML.match(c.args[0].value)
                and isinstance(c.func.value, ast.Name)
                and c.func.value.id in params
            ):
                stmt = next(s for s in fn.body if s.lineno <= c.lineno <= (s.end_lineno or s.lineno))
                block = "\n".join(lines[stmt.lineno - 1 : stmt.end_lineno])
                indent = re.match(r"\s*", lines[stmt.lineno - 1]).group(0)
                if text.count(block) == 1:
                    out.append(
                        Candidate(
                            file,
                            c.lineno,
                            "sql_query",
                            "dml-without-commit",
                            f"{fn.name}() writes with {c.args[0].value.split()[0]} but never commits; "
                            "the change is invisible to other connections and lost on close.",
                            [
                                {
                                    "file": file,
                                    "old": block,
                                    "new": f"{block}\n{indent}{c.func.value.id}.commit()",
                                }
                            ],
                            0.5,
                        )
                    )
    return out


# --- schema mismatch --------------------------------------------------------
def _string_literals(ctx: Context) -> set[str]:
    out = set()
    for text in ctx.texts.values():
        tree = _parse(text)
        if tree:
            out |= {
                n.value
                for n in ast.walk(tree)
                if isinstance(n, ast.Constant)
                and isinstance(n.value, str)
                and re.fullmatch(r"[a-z_][a-z0-9_]*", n.value)
            }
    return out


def missing_key_rename(file: str, text: str, ctx: Context) -> list[Candidate]:
    keys = set(re.findall(r"KeyError: '([^']+)'", ctx.evidence_text))
    out = []
    for key in keys:
        options = [s for s in _string_literals(ctx) if s != key]
        close = sorted(
            difflib.get_close_matches(key, options, n=3, cutoff=0.5),
            key=lambda s: (key not in s, -difflib.SequenceMatcher(None, key, s).ratio()),
        )
        if not close:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            for q in ('"', "'"):
                sub = f"[{q}{key}{q}]"
                if sub in line:
                    edits = _line_edit(file, text, i, sub, f"[{q}{close[0]}{q}]")
                    if edits:
                        out.append(
                            Candidate(
                                file,
                                i,
                                "schema_mismatch",
                                "renamed-key",
                                f"Payload has no key '{key}'; producer emits '{close[0]}'.",
                                edits,
                                0.6,
                            )
                        )
    return out


def missing_column(file: str, text: str, ctx: Context) -> list[Candidate]:
    cols = set(re.findall(r"no such column: (\w+)", ctx.evidence_text))
    known = set()
    for t in ctx.texts.values():
        for body in re.findall(r"CREATE TABLE[^(]*\((.*?)\)\s*[\"']", t, flags=re.S | re.I):
            known |= {p.strip().split()[0] for p in body.split(",") if p.strip()}
    out = []
    for col in cols:
        close = difflib.get_close_matches(col, sorted(known - {col}), n=1, cutoff=0.4)
        if not close:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if re.search(rf"\b{col}\b", line) and re.search(r"[\"']", line):
                edits = _line_edit(file, text, i, col, close[0])
                if edits:
                    out.append(
                        Candidate(
                            file,
                            i,
                            "schema_mismatch",
                            "unknown-column",
                            f"Query references column '{col}' but the schema defines '{close[0]}'.",
                            edits,
                            0.6,
                        )
                    )
    return out


# --- configuration ----------------------------------------------------------
_ORIGIN = re.compile(r"([\"'])(https?://[^\"'/\s]+)/\1")


def origin_trailing_slash(file: str, text: str, ctx: Context) -> list[Candidate]:
    if "origin" not in text.lower():
        return []
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        for m in _ORIGIN.finditer(line):
            edits = _line_edit(file, text, i, m.group(0), f"{m.group(1)}{m.group(2)}{m.group(1)}")
            if edits:
                out.append(
                    Candidate(
                        file,
                        i,
                        "cors_config",
                        "origin-trailing-slash",
                        "Browsers send Origin without a trailing slash, so this allowed "
                        "origin never matches.",
                        edits,
                        0.55,
                    )
                )
    return out


_ENV_BOOL = re.compile(r"os\.(?:getenv|environ\.get)\(\s*([\"'][\w.]+[\"'])\s*,\s*(True|False)\s*\)")


def env_bool_default(file: str, text: str, ctx: Context) -> list[Candidate]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        m = _ENV_BOOL.search(line)
        if m:
            default = '"true"' if m.group(2) == "True" else '"false"'
            new = f'os.getenv({m.group(1)}, {default}).strip().lower() in {{"1", "true", "yes", "on"}}'
            edits = _line_edit(file, text, i, m.group(0), new)
            if edits:
                out.append(
                    Candidate(
                        file,
                        i,
                        "env_config",
                        "env-bool-default",
                        "Environment variables are strings; any non-empty value such as "
                        "'false' is truthy. Parse the value explicitly.",
                        edits,
                        0.55,
                    )
                )
    return out


# --- shared state / time ----------------------------------------------------
_MUTABLE = (ast.List, ast.Dict, ast.Set)


def mutable_default(file: str, text: str, ctx: Context) -> list[Candidate]:
    tree = _parse(text)
    if not tree:
        return []
    lines = text.splitlines()
    out = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        args = fn.args.args[len(fn.args.args) - len(fn.args.defaults) :]
        for arg, default in zip(args, fn.args.defaults, strict=True):
            is_call = isinstance(default, ast.Call) and ast.unparse(default.func) in ("list", "dict", "set")
            if (
                not (isinstance(default, _MUTABLE) or is_call)
                or fn.lineno != fn.body[0].lineno - 1
                and fn.lineno != default.lineno
            ):
                continue
            literal = ast.get_source_segment(text, default)
            first = fn.body[0]
            has_doc = isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant)
            insert_after = first.end_lineno if has_doc else fn.body[0].lineno - 1
            indent = re.match(r"\s*", lines[fn.body[0].lineno - 1]).group(0)
            old_block = "\n".join(lines[fn.lineno - 1 : insert_after])
            sig_old = lines[fn.lineno - 1]
            pattern = re.compile(rf"\b{arg.arg}(\s*:\s*[^=,)]+)?\s*=\s*{re.escape(literal)}")
            m = pattern.search(sig_old)
            if not m:
                continue
            annot = (m.group(1) or "").strip()
            repl = f"{arg.arg}{annot} | None = None" if annot else f"{arg.arg}=None"
            new_sig = sig_old[: m.start()] + repl + sig_old[m.end() :]
            guard = f"{indent}if {arg.arg} is None:\n{indent}    {arg.arg} = {literal}"
            new_block = "\n".join([new_sig] + lines[fn.lineno : insert_after] + [guard])
            if text.count(old_block) == 1:
                out.append(
                    Candidate(
                        file,
                        fn.lineno,
                        "mutable_state",
                        "mutable-default-argument",
                        f"Parameter '{arg.arg}' defaults to a mutable {literal} that is shared across calls.",
                        [{"file": file, "old": old_block, "new": new_block}],
                        0.55,
                    )
                )
    return out


_NAIVE = re.compile(r"datetime\.(?:now|utcnow)\(\)")


def naive_datetime(file: str, text: str, ctx: Context) -> list[Candidate]:
    out = []
    lines = text.splitlines()
    imp = next((i for i, ln in enumerate(lines, 1) if re.match(r"from datetime import ", ln)), None)
    for i, line in enumerate(lines, 1):
        m = _NAIVE.search(line)
        if not m:
            continue
        edits = _line_edit(file, text, i, m.group(0), "datetime.now(timezone.utc)")
        if not edits:
            continue
        if imp and "timezone" not in lines[imp - 1]:
            edits = [{"file": file, "old": lines[imp - 1], "new": lines[imp - 1] + ", timezone"}] + edits
        out.append(
            Candidate(
                file,
                i,
                "timezone",
                "naive-datetime",
                "datetime.now() without tz returns a naive datetime that cannot be "
                "compared with aware timestamps.",
                edits,
                0.5,
            )
        )
    return out


DETECTORS = [
    slice_upper_minus_one,
    range_len_minus_one,
    unawaited_coroutine,
    dangling_task,
    sql_fstring,
    dml_without_commit,
    missing_key_rename,
    missing_column,
    origin_trailing_slash,
    env_bool_default,
    mutable_default,
    naive_datetime,
]

CATEGORY_KEYWORDS = {
    "off_by_one": ["fewer", "one short", "last", "drops", "exceed", "extra", "missing row"],
    "async_concurrency": ["coroutine", "await", "concurrent", "async", "event loop", "task"],
    "sql_query": ["sql", "query", "sqlite", "injection", "commit", "transaction", "rows"],
    "schema_mismatch": ["keyerror", "column", "field", "renamed", "migration", "schema", "v2"],
    "cors_config": ["cors", "origin", "preflight", "access-control"],
    "env_config": ["env", "environment", "variable", "config", "setting"],
    "mutable_state": ["shared", "accumulat", "growing", "leak", "other users"],
    "timezone": ["timezone", "offset", "naive", "aware", "utc"],
}


def detect(ctx: Context) -> list[Candidate]:
    found: list[Candidate] = []
    for file, text in ctx.texts.items():
        if file.startswith("tests/"):
            continue
        for det in DETECTORS:
            found.extend(det(file, text, ctx))
    return found
