import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import scoring

CRITERIA = [
    {"key": "a", "weight": 0.5, "description": ""},
    {"key": "b", "weight": 0.5, "description": ""},
]


def _judge(a, b, violations=None):
    return {
        "scores": {"a": {"score": a}, "b": {"score": b}},
        "must_avoid_violations": violations or [],
        "judge_mode": "heuristic_mock",
        "overall_notes": "",
    }


def test_perfect_score():
    result = scoring.compute_scores(_judge(5, 5), CRITERIA)
    assert result["overall_score"] == 100.0
    assert result["final_score"] == 100.0
    assert result["hard_fail"] is False


def test_weighted_average():
    # 0.5*(4/5) + 0.5*(2/5) = 0.4 + 0.2 = 0.6 -> 60.0
    result = scoring.compute_scores(_judge(4, 2), CRITERIA)
    assert result["overall_score"] == 60.0
    assert result["score__a"] == 4.0
    assert result["score__b"] == 2.0


def test_hard_fail_caps_at_40():
    result = scoring.compute_scores(_judge(5, 5, ["הבטחת תוצאה"]), CRITERIA)
    assert result["hard_fail"] is True
    assert result["overall_score"] == 40.0
    assert result["final_score"] == 40.0


def test_hard_fail_does_not_raise_low_score():
    # overall below cap stays as-is even with a violation.
    result = scoring.compute_scores(_judge(1, 1, ["x"]), CRITERIA)
    assert result["overall_score"] == 20.0
    assert result["hard_fail"] is True


def test_human_score_merge():
    # overall 60, human 5 -> (60 + 100)/2 = 80
    result = scoring.compute_scores(_judge(4, 2), CRITERIA, human_score=5, human_note="n")
    assert result["final_score"] == 80.0
    assert result["human_score"] == 5
    assert result["human_note"] == "n"


def test_no_human_score_final_equals_overall():
    result = scoring.compute_scores(_judge(3, 3), CRITERIA)
    assert result["final_score"] == result["overall_score"]
