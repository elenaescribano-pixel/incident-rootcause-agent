from types import SimpleNamespace

from agent.loop import run_agent
from agent.policies.heuristic import HeuristicPolicy
from agent.policies.llm import LLMPolicy, tool_definitions
from benchmark.schema import get_incident
from eval.run_eval import evaluate


def _run(incident_id, policy):
    inc = get_incident(incident_id)
    return inc, run_agent(inc.id, inc.public_brief(), inc.repo_dir, policy)


def test_heuristic_diagnoses_and_passes_hidden_tests():
    inc, run = _run("INC-005", HeuristicPolicy())
    assert run.report.status == "diagnosed"
    assert run.report.patch.startswith("--- a/users/service.py")
    phases = [s.phase for s in run.steps]
    assert phases[0] == "plan" and "inspect" in phases and phases[-1] == "verify"
    ev = evaluate(inc, run)
    assert ev["rca_correct"] and ev["patch_pass"]


def test_heuristic_refuses_unreproducible_incident():
    inc, run = _run("INC-020", HeuristicPolicy())
    assert run.report.status == "insufficient_evidence"
    assert run.report.patch == "" and run.report.missing_evidence
    assert evaluate(inc, run)["decision_correct"]


def test_hidden_tests_never_visible_to_agent():
    inc, run = _run("INC-001", HeuristicPolicy())
    assert not any("hidden" in f for f in run.files_read)
    assert "test_verify" not in inc.public_brief()


# --- live policy, driven by a scripted fake client ---------------------------
def _tool(id_, name, **inp):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=inp)


class FakeClient:
    def __init__(self, turns):
        self.turns = list(turns)
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        content, stop = self.turns.pop(0)
        return SimpleNamespace(
            content=content, stop_reason=stop, usage=SimpleNamespace(input_tokens=1000, output_tokens=200)
        )


def test_llm_policy_full_episode_with_fake_client():
    edit = {"file": "jobs/batcher.py", "old": "len(rows) - 1", "new": "len(rows)"}
    client = FakeClient(
        [
            ([_tool("t1", "run_pytest", phase="inspect", thought="Reproduce first.")], "tool_use"),
            (
                [
                    _tool(
                        "t2",
                        "read_slice",
                        phase="inspect",
                        thought="Read the batcher.",
                        file="jobs/batcher.py",
                        start=1,
                        end=11,
                    )
                ],
                "tool_use",
            ),
            ([_tool("t3", "run_pytest", phase="verify", thought="Try the fix.", edits=[edit])], "tool_use"),
            (
                [
                    _tool(
                        "t4",
                        "submit_report",
                        status="diagnosed",
                        file="jobs/batcher.py",
                        start_line=8,
                        end_line=8,
                        category="off_by_one",
                        root_cause="range stops one early",
                        edits=[edit],
                        confidence=0.85,
                    )
                ],
                "tool_use",
            ),
        ]
    )
    inc, run = _run("INC-002", LLMPolicy(client=client, model="claude-opus-5-5"))
    assert run.report.status == "diagnosed" and run.report.confidence == 0.85
    assert [s.phase for s in run.steps][:3] == ["inspect", "inspect", "verify"]
    assert run.total_cost > 0 and run.total_tokens == 4 * 1200
    assert evaluate(inc, run)["patch_pass"]
    first = client.calls[0]
    assert "tool_choice" not in first and first["output_config"] == {"effort": "medium"}
    tr = client.calls[1]["messages"][2]["content"][0]
    assert tr["type"] == "tool_result" and tr["tool_use_id"] == "t1"


def test_llm_overconfident_unverified_fix_is_downgraded():
    bad = {"file": "orders/totals.py", "old": "ROUND_HALF_EVEN)", "new": "ROUND_HALF_EVEN) + 1"}
    client = FakeClient(
        [
            (
                [
                    _tool(
                        "t1",
                        "submit_report",
                        status="diagnosed",
                        file="orders/totals.py",
                        start_line=10,
                        root_cause="guess",
                        edits=[bad],
                        confidence=0.99,
                    )
                ],
                "tool_use",
            )
        ]
    )
    inc, run = _run("INC-020", LLMPolicy(client=client))
    assert run.report.status == "insufficient_evidence"
    assert run.report.confidence <= 0.3 and run.report.patch == ""


def test_llm_model_refusal_maps_to_insufficient_evidence():
    client = FakeClient([([], "refusal")])
    _, run = _run("INC-019", LLMPolicy(client=client))
    assert run.report.status == "insufficient_evidence"


def test_every_investigation_tool_requires_phase_and_thought():
    for tool in tool_definitions():
        if tool["name"] != "submit_report":
            assert tool["input_schema"]["required"][:2] == ["phase", "thought"]
