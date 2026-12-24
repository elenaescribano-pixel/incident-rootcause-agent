from agent.patching import Edit, apply_edits
from agent.policies.detectors import Context, detect


def _fix(src: str, evidence: str = "") -> tuple[str, str]:
    cands = detect(Context(texts={"m.py": src}, evidence_text=evidence))
    assert cands, "expected a candidate"
    c = cands[0]
    return c.detector, apply_edits({"m.py": src}, [Edit(**e) for e in c.edits])["m.py"]


def test_mutable_default_with_docstring():
    det, out = _fix('def f(x, acc=[]):\n    """Doc."""\n    acc.append(x)\n    return acc\n')
    assert det == "mutable-default-argument"
    ns: dict = {}
    exec(out, ns)
    assert ns["f"](1) == [1] and ns["f"](2) == [2]


def test_sql_fstring_parameterised():
    src = "def q(c, n):\n    return c.execute(f\"SELECT * FROM t WHERE n = '{n}'\")\n"
    det, out = _fix(src)
    assert det == "sql-string-interpolation"
    assert '"SELECT * FROM t WHERE n = ?", (n,)' in out


def test_naive_datetime_adds_import():
    src = "from datetime import datetime\n\ndef f(t):\n    return datetime.now() > t\n"
    det, out = _fix(src)
    assert det == "naive-datetime"
    assert "from datetime import datetime, timezone" in out
    assert "datetime.now(timezone.utc)" in out


def test_renamed_key_uses_evidence():
    src = 'P = {"amount_cents": 1}\n\ndef f(p):\n    return p["amount"]\n'
    det, out = _fix(src, evidence="KeyError: 'amount'")
    assert det == "renamed-key" and 'p["amount_cents"]' in out


def test_clean_code_yields_nothing():
    src = "import os\n\ndef f(items):\n    return items[0:len(items)]\n"
    assert detect(Context(texts={"m.py": src}, evidence_text="")) == []
