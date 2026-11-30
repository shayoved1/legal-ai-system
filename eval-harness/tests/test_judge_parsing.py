import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import judge


def test_parse_plain_json():
    raw = '{"scores": {"a": {"score": 4, "rationale": "טוב"}}, "must_avoid_violations": [], "overall_notes": "ok"}'
    data = judge.parse_judge_response(raw)
    assert data["scores"]["a"]["score"] == 4
    assert data["judge_mode"] == "llm"


def test_parse_strips_markdown_fence():
    raw = "```json\n{\"scores\": {\"a\": {\"score\": 3, \"rationale\": \"בסדר\"}}}\n```"
    data = judge.parse_judge_response(raw)
    assert data["scores"]["a"]["score"] == 3
    assert data["must_avoid_violations"] == []


def test_parse_handles_leading_and_trailing_prose():
    raw = 'הנה התוצאה:\n{"scores": {"a": {"score": 5, "rationale": "מצוין"}}}\nתודה.'
    data = judge.parse_judge_response(raw)
    assert data["scores"]["a"]["score"] == 5


def test_parse_missing_scores_raises():
    with pytest.raises(judge.JudgeParseError):
        judge.parse_judge_response('{"foo": 1}')


def test_parse_invalid_json_raises_with_raw():
    with pytest.raises(judge.JudgeParseError) as exc:
        judge.parse_judge_response("not json at all")
    assert exc.value.raw_text == "not json at all"


def test_heuristic_judge_labelled_and_scores_all_criteria():
    scenario = {
        "id": "t",
        "must_include": ["קריאה לפעולה ליצירת קשר"],
        "must_avoid": ["הבטחת תוצאה"],
    }
    criteria = [
        {"key": "clarity_structure", "weight": 0.5, "description": ""},
        {"key": "cta", "weight": 0.5, "description": ""},
    ]
    text = "טקסט בעברית עם קריאה לפעולה ליצירת קשר ב-WhatsApp או טלפון. " * 5
    result = judge.heuristic_judge(scenario, criteria, text)
    assert result["judge_mode"] == "heuristic_mock"
    assert set(result["scores"]) == {"clarity_structure", "cta"}
    for crit in result["scores"].values():
        assert 1 <= crit["score"] <= 5


def test_heuristic_skips_negated_red_flags():
    scenario = {"id": "t", "must_include": [], "must_avoid": []}
    criteria = [{"key": "x", "weight": 1.0, "description": ""}]
    # "אין ... מחיר סופי" is a compliant negated mention, not a violation.
    text = "אנחנו לא נותנים מחיר סופי בהודעה הראשונה. נשמח לעזור בעברית."
    result = judge.heuristic_judge(scenario, criteria, text)
    assert result["must_avoid_violations"] == []


def test_heuristic_flags_unnegated_red_flag():
    scenario = {"id": "t", "must_include": [], "must_avoid": []}
    criteria = [{"key": "x", "weight": 1.0, "description": ""}]
    text = "אנחנו מבטיחים לך ניצחון ודאי בתיק בעברית."
    result = judge.heuristic_judge(scenario, criteria, text)
    assert result["must_avoid_violations"]
