"""Combine judge scores (+ optional human score) into a final, flat result.

``overall_score = round(100 * sum(weight_i * score_i / 5), 1)``. A ``must_avoid``
violation caps ``overall_score`` at 40 and sets ``hard_fail: true``. A human 1-5
score, when present, is merged into ``final_score`` (default: average of
``overall_score`` and ``human_score * 20``); otherwise ``final_score`` equals
``overall_score``.
"""

from __future__ import annotations

HARD_FAIL_CAP = 40.0


def compute_scores(
    judge_result: dict,
    criteria: list[dict],
    human_score: float | None = None,
    human_note: str = "",
) -> dict:
    scores = judge_result.get("scores", {})
    weighted = 0.0
    per_criterion = {}
    for c in criteria:
        key = c["key"]
        weight = float(c["weight"])
        raw = scores.get(key, {})
        score = float(raw.get("score", 0) or 0)
        weighted += weight * (score / 5.0)
        per_criterion[f"score__{key}"] = score

    overall = round(100.0 * weighted, 1)
    violations = judge_result.get("must_avoid_violations") or []
    hard_fail = bool(violations)
    if hard_fail and overall > HARD_FAIL_CAP:
        overall = HARD_FAIL_CAP

    if human_score is not None:
        final = round((overall + float(human_score) * 20.0) / 2.0, 1)
    else:
        final = overall

    result = {
        "overall_score": overall,
        "hard_fail": hard_fail,
        "must_avoid_violations": violations,
        "human_score": human_score,
        "human_note": human_note,
        "final_score": final,
        "judge_mode": judge_result.get("judge_mode", "unknown"),
        "overall_notes": judge_result.get("overall_notes", ""),
    }
    result.update(per_criterion)
    return result
