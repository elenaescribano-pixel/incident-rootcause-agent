"""Aggregate metrics over evaluated runs.

Definitions (n = all incidents, A = answerable, U = unanswerable):
  root_cause_accuracy   correct diagnoses / |A|. Correct = right file and suspected
                        lines within +-2 of the ground-truth lines.
  category_accuracy     correct category among answerable incidents / |A|.
  patch_pass_at_1       reports whose single patch passes the hidden tests / |A|.
  coverage              answered (not refused) / n.
  selective_accuracy    correct diagnoses / answered. Precision of what we ship.
  refusal_recall        refused unanswerable / |U|.
  hallucinated_fix_rate unanswerable incidents that received a patch / |U|.
  false_refusal_rate    answerable incidents refused / |A|.
  refusal_calibration   mean(refusal_recall, selective_accuracy). Blanket refusal
                        scores 0.5 at best, and so does always answering.
  brier                 mean squared error between confidence and correctness.
  retrieval_precision@3 share of the first search's top-3 chunks that sit in the
                        ground-truth file; retrieval_hit@3 and mrr as usual.
"""

from __future__ import annotations

from statistics import mean


def _safe(num: float, den: float) -> float:
    return round(num / den, 4) if den else 0.0


def compute(evals: list[dict]) -> dict:
    ans = [e for e in evals if e["answerable"]]
    una = [e for e in evals if not e["answerable"]]
    answered = [e for e in evals if not e["refused"]]
    correct = [e for e in ans if e["rca_correct"]]
    retr = [e for e in ans if e["retrieval"] is not None]
    selective = _safe(len(correct), len(answered))
    refusal_recall = _safe(sum(e["refused"] for e in una), len(una))
    return {
        "incidents": len(evals),
        "answerable": len(ans),
        "root_cause_accuracy": _safe(len(correct), len(ans)),
        "category_accuracy": _safe(sum(e["category_correct"] for e in ans), len(ans)),
        "patch_pass_at_1": _safe(sum(e["patch_pass"] for e in ans), len(ans)),
        "avg_steps": round(mean(e["steps"] for e in evals), 2) if evals else 0.0,
        "avg_cost_usd": round(mean(e["cost_usd"] for e in evals), 5) if evals else 0.0,
        "total_tokens": sum(e["tokens"] for e in evals),
        "coverage": _safe(len(answered), len(evals)),
        "selective_accuracy": selective,
        "refusal_recall": refusal_recall,
        "hallucinated_fix_rate": _safe(sum(not e["refused"] for e in una), len(una)),
        "false_refusal_rate": _safe(sum(e["refused"] for e in ans), len(ans)),
        "refusal_calibration": round((refusal_recall + selective) / 2, 4),
        "brier": round(mean((e["confidence"] - float(e["decision_correct"])) ** 2 for e in evals), 4)
        if evals
        else 0.0,
        "retrieval_precision_at_3": round(mean(e["retrieval"]["precision_at_3"] for e in retr), 4)
        if retr
        else 0.0,
        "retrieval_hit_at_3": _safe(sum(e["retrieval"]["hit_at_3"] for e in retr), len(retr)),
        "retrieval_mrr": round(mean(e["retrieval"]["rr"] for e in retr), 4) if retr else 0.0,
    }
