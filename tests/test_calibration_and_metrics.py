from agent.calibration import calibrate, should_answer
from eval.metrics import compute


def test_calibration_caps():
    assert calibrate(0.9, reproduced=True, fixed=True, applied=True) == (0.9, [])
    conf, reasons = calibrate(0.9, reproduced=False, fixed=True, applied=True)
    assert conf == 0.3 and not should_answer(conf) and reasons
    assert calibrate(0.9, reproduced=True, fixed=False, applied=True)[0] == 0.2
    assert calibrate(0.9, reproduced=True, fixed=False, applied=False)[0] == 0.1


def _ev(answerable, refused, correct):
    return {
        "answerable": answerable,
        "refused": refused,
        "rca_correct": correct,
        "category_correct": correct,
        "patch_pass": correct,
        "decision_correct": correct if answerable else refused,
        "confidence": 0.9 if not refused else 0.1,
        "steps": 5,
        "cost_usd": 0.0,
        "tokens": 0,
        "retrieval": None,
    }


def test_blanket_refusal_is_not_rewarded():
    evals = [_ev(True, True, False)] * 8 + [_ev(False, True, False)] * 2
    m = compute(evals)
    assert m["refusal_recall"] == 1.0 and m["selective_accuracy"] == 0.0
    assert m["refusal_calibration"] == 0.5


def test_always_answering_is_not_rewarded():
    evals = [_ev(True, False, True)] * 8 + [_ev(False, False, False)] * 2
    m = compute(evals)
    assert m["hallucinated_fix_rate"] == 1.0
    assert m["refusal_calibration"] == 0.4
