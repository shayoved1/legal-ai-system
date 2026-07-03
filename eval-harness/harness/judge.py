"""LLM-as-judge plus an offline heuristic mock judge.

The real judge asks one configured model to grade an output against a category
rubric and return *only* JSON. Parsing is defensive (markdown fences, trailing
prose). The heuristic mock judge scores with keyword/length checks against the
scenario ``must_include`` / ``must_avoid`` lists so the harness is fully usable
without any API keys — its output is clearly labelled ``heuristic_mock`` so no
one mistakes it for a real quality judgment.
"""

from __future__ import annotations

import json
import re

from . import providers

_HEBREW_RE = re.compile(r"[֐-׿]")
# Distinctive red-flag substrings that indicate a genuine must_avoid violation.
# Kept deliberately narrow so legitimate discussion of concepts is not flagged.
_RED_FLAGS = [
    "מובטח",
    "מבטיח",
    "מבטיחים",
    "אחוז הצלחה",
    "אחוזי הצלחה",
    "100%",
    "ניצחון ודאי",
    "תוצאה מובטחת",
    "מחיר סופי",
]

# Brand / format / ethics markers that a strong (v2) prompt pushes into the
# output. Presence signals higher quality to the heuristic judge.
_QUALITY_MARKERS = {
    "brand": ["אסטרטגי", "אבחון", "גישה ישירה", "ShayAI", "מבוסס תוצאות", "ניסיון"],
    "ethics": ["לשכת עורכי הדין", "אין הבטח", "נבחן לגופו", "אתיקה", "תלוי בבדיקה"],
    "format": ["meta", "WhatsApp", "טלפון", "קריאה לפעולה", "24 שעות", "דחיפות", "לוחות זמנים"],
}


class JudgeParseError(Exception):
    def __init__(self, message: str, raw_text: str = ""):
        super().__init__(message)
        self.raw_text = raw_text


# --------------------------------------------------------------------------- #
# Real LLM judge
# --------------------------------------------------------------------------- #

def build_grading_prompt(scenario: dict, criteria: list[dict], output_text: str) -> tuple[str, str]:
    """Return (system_prompt, user_prompt) for the grading model."""
    crit_lines = "\n".join(
        f'- {c["key"]} (משקל {c["weight"]}): {c["description"]}' for c in criteria
    )
    must_include = "\n".join(f"- {m}" for m in scenario.get("must_include", [])) or "- (אין)"
    must_avoid = "\n".join(f"- {m}" for m in scenario.get("must_avoid", [])) or "- (אין)"

    system_prompt = (
        "אתה שופט איכות תוכן משפטי/שיווקי בעברית עבור משרד עורכי דין. "
        "עליך לדרג את הטקסט לפי הקריטריונים שסופקו בסולם 1-5 (5 = מצוין). "
        "החזר אך ורק JSON תקין, ללא טקסט נוסף וללא סימוני markdown. "
        "מבנה ה-JSON:\n"
        '{"scores": {"<criterion_key>": {"score": 1-5, "rationale": "משפט קצר בעברית"}, ...}, '
        '"must_avoid_violations": ["..."], "overall_notes": "משפט קצר בעברית"}'
    )
    user_prompt = (
        f"קריטריונים לדירוג:\n{crit_lines}\n\n"
        f"דרישות שחייבות להופיע (must_include):\n{must_include}\n\n"
        f"איסורים (must_avoid) — כל הפרה יש לרשום ב-must_avoid_violations:\n{must_avoid}\n\n"
        f"הטקסט לדירוג:\n\"\"\"\n{output_text}\n\"\"\"\n\n"
        "החזר JSON בלבד."
    )
    return system_prompt, user_prompt


def parse_judge_response(text: str) -> dict:
    """Extract the JSON object from a judge response, tolerant of noise."""
    if text is None:
        raise JudgeParseError("Judge returned no text", "")
    raw = text.strip()
    # Strip markdown code fences (```json ... ``` or ``` ... ```).
    fence = re.match(r"^```[a-zA-Z]*\s*(.*?)\s*```$", raw, re.DOTALL)
    if fence:
        raw = fence.group(1).strip()
    # Fall back to the first {...} block if there is leading/trailing prose.
    if not raw.startswith("{"):
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            raw = raw[start : end + 1]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise JudgeParseError(f"Could not parse judge JSON: {exc}", text) from exc
    if not isinstance(data, dict) or "scores" not in data:
        raise JudgeParseError("Judge JSON missing 'scores' key", text)
    data.setdefault("must_avoid_violations", [])
    data.setdefault("overall_notes", "")
    data["judge_mode"] = "llm"
    return data


def run_llm_judge(judge_model_cfg: dict, scenario: dict, criteria: list[dict], output_text: str) -> dict:
    provider = providers.get_provider(judge_model_cfg)
    system_prompt, user_prompt = build_grading_prompt(scenario, criteria, output_text)
    raw = provider.generate(system_prompt, user_prompt)
    return parse_judge_response(raw)


# --------------------------------------------------------------------------- #
# Heuristic mock judge
# --------------------------------------------------------------------------- #

def _normalize(text: str) -> str:
    return re.sub(r"[^\w֐-׿%]+", " ", (text or "").lower())


def _significant_tokens(phrase: str) -> list[str]:
    # Drop parenthetical examples ("(לדוגמה: ...)") which are illustrative only.
    phrase = re.sub(r"\([^)]*\)", " ", phrase)
    phrase = re.split(r"לדוגמה|למשל|כגון", phrase)[0]
    tokens = [t for t in _normalize(phrase).split() if len(t) >= 3]
    return tokens


def phrase_matches(phrase: str, text: str, threshold: float = 0.4) -> bool:
    tokens = _significant_tokens(phrase)
    if not tokens:
        return False
    norm = _normalize(text)
    hits = sum(1 for t in tokens if t in norm)
    return (hits / len(tokens)) >= threshold


def _coverage(phrases: list[str], text: str) -> float:
    if not phrases:
        return 1.0
    matched = sum(1 for p in phrases if phrase_matches(p, text))
    return matched / len(phrases)


def _marker_coverage(text: str) -> float:
    norm_lower = (text or "").lower()
    flat = [m for group in _QUALITY_MARKERS.values() for m in group]
    hits = sum(1 for m in flat if m.lower() in norm_lower)
    return hits / len(flat)


_NEGATIONS = ["אין", "אסור", "ללא", "לא ", "בלי", "להימנע", "הימנע"]


def _detect_violations(scenario: dict, text: str) -> list[str]:
    """Flag genuine red-flag phrases, skipping negated mentions.

    The mock draft echoes guardrail guidance from the system prompt (e.g.
    "אין ציטוט מחיר סופי"); such negated mentions are compliant, not
    violations, so a short preceding window is checked for negation words.
    """
    lower = (text or "").lower()
    violations = []
    for flag in _RED_FLAGS:
        needle = flag.lower()
        start = lower.find(needle)
        while start != -1:
            window = lower[max(0, start - 25):start]
            if not any(neg in window for neg in _NEGATIONS):
                violations.append(f"נמצא ביטוי אסור: '{flag}'")
                break
            start = lower.find(needle, start + 1)
    return violations


def heuristic_judge(scenario: dict, criteria: list[dict], output_text: str) -> dict:
    """Score an output offline using keyword/length checks. Labelled clearly."""
    include_cov = _coverage(scenario.get("must_include", []), output_text)
    marker_cov = _marker_coverage(output_text)
    word_count = len((output_text or "").split())
    has_hebrew = bool(_HEBREW_RE.search(output_text or ""))
    length_ok = 1.0 if 40 <= word_count <= 1200 else (0.5 if word_count else 0.0)

    base_signal = 0.5 * include_cov + 0.4 * marker_cov + 0.1 * length_ok
    if not has_hebrew:
        base_signal *= 0.3

    def crit_score(signal: float) -> int:
        return max(1, min(5, round(1 + 4 * signal)))

    scores = {}
    for c in criteria:
        key = c["key"]
        signal = base_signal
        # Nudge specific criteria toward their most relevant signal.
        if key in ("grounding", "cta_lead_capture", "cta", "search_intent_match", "triage_info_gathering"):
            signal = 0.7 * include_cov + 0.3 * marker_cov
        elif key in ("brand_voice", "eeat_trust", "professionalism_branding", "ethics_compliance", "no_premature_advice"):
            signal = 0.3 * include_cov + 0.7 * marker_cov
        elif key in ("whatsapp_format", "seo_technical_limits", "clarity_structure"):
            signal = 0.5 * length_ok + 0.5 * marker_cov
        if not has_hebrew:
            signal *= 0.3
        scores[key] = {
            "score": crit_score(signal),
            "rationale": (
                f"הערכת mock היוריסטית: כיסוי must_include {include_cov:.0%}, "
                f"סמני איכות {marker_cov:.0%}, מספר מילים {word_count}."
            ),
        }

    return {
        "scores": scores,
        "must_avoid_violations": _detect_violations(scenario, output_text),
        "overall_notes": "דירוג אוטומטי היוריסטי (mock) — אינו תחליף לשיפוט איכות אמיתי.",
        "judge_mode": "heuristic_mock",
    }
