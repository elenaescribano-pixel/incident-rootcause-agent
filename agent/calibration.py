"""Calibrated refusal.

A policy proposes a diagnosis with a self-reported confidence. Before it becomes a
report, the loop checks it against hard evidence and caps the confidence:

* no failing reproduction  -> the bug was never observed, cap at 0.30
* patch does not fix tests -> the hypothesis is refuted, cap at 0.20
* patch fails to apply     -> nothing to verify, cap at 0.10

Anything below ANSWER_THRESHOLD is reported as "insufficient evidence" instead of a
fix. The agent is rewarded for refusing on unanswerable incidents and penalised for
refusing answerable ones (see eval/metrics.py), so blanket refusal does not pay.
"""

from __future__ import annotations

ANSWER_THRESHOLD = 0.5


def calibrate(confidence: float, *, reproduced: bool, fixed: bool, applied: bool) -> tuple[float, list[str]]:
    reasons: list[str] = []
    c = max(0.0, min(1.0, confidence))
    if not applied:
        c = min(c, 0.10)
        reasons.append("proposed patch could not be applied")
    if not reproduced:
        c = min(c, 0.30)
        reasons.append("no failing test reproduces the reported behaviour")
    if applied and not fixed:
        c = min(c, 0.20)
        reasons.append("proposed patch does not make the visible tests pass")
    return round(c, 2), reasons


def should_answer(confidence: float) -> bool:
    return confidence >= ANSWER_THRESHOLD
