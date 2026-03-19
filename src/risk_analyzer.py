"""
Legal Risk Analyzer – ניתוח סיכונים וחוזק טענות.

Deep legal analysis module providing:
  - Argument strength assessment (per argument)
  - Risk evaluation (probability × impact)
  - Success probability estimation
  - Recommended legal strategy
  - Weakness identification
  - Counter-argument prediction
  - Cost-benefit analysis framework
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("LegalAgent.RiskAnalyzer")


# ===================================================================
#  DATA STRUCTURES
# ===================================================================

@dataclass
class ArgumentAssessment:
    """Assessment of a single legal argument."""
    argument: str
    strength: str = ""  # "strong" | "moderate" | "weak" | "unknown"
    strength_score: float = 0.0  # 0-1
    supporting_evidence: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)
    counter_arguments: list[str] = field(default_factory=list)
    relevant_precedents: list[str] = field(default_factory=list)
    recommendation: str = ""


@dataclass
class RiskItem:
    """A single identified risk."""
    risk: str
    probability: str = ""  # "high" | "medium" | "low"
    impact: str = ""       # "high" | "medium" | "low"
    risk_score: float = 0.0  # probability × impact (0-1)
    mitigation: str = ""   # how to reduce this risk
    category: str = ""     # "procedural" | "substantive" | "evidential" | "financial"


@dataclass
class StrategicOption:
    """A possible legal strategy."""
    strategy: str
    pros: list[str] = field(default_factory=list)
    cons: list[str] = field(default_factory=list)
    recommended: bool = False
    estimated_duration: str = ""
    estimated_cost_level: str = ""  # "low" | "medium" | "high"


@dataclass
class RiskAnalysis:
    """Complete risk analysis of a legal case."""
    file_name: str = ""

    # Overall assessment
    overall_strength: str = ""  # "strong" | "moderate" | "weak"
    success_probability: float = 0.0  # 0-1
    overall_risk_level: str = ""  # "high" | "medium" | "low"

    # Per-argument analysis
    argument_assessments: list[ArgumentAssessment] = field(default_factory=list)

    # Risk register
    risks: list[RiskItem] = field(default_factory=list)

    # Strategic options
    strategic_options: list[StrategicOption] = field(default_factory=list)

    # Recommendations
    primary_recommendation: str = ""
    key_actions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    # Metadata
    confidence: float = 0.0
    provider: str = ""
    model: str = ""


# ===================================================================
#  RULE-BASED ANALYSIS
# ===================================================================

# Argument strength indicators
STRONG_INDICATORS = [
    r'הוכח(?:ה)?\s+(?:כדבעי|באופן\s+מספק)',
    r'(?:ראיות|עדויות)\s+(?:חד[- ]משמעי|ברור|מוצק)',
    r'בהתאם\s+ל(?:הלכ|פסיק)(?:ת|ת)\s+(?:בית\s+המשפט\s+ה)?עליון',
    r'(?:חוק|סעיף)\s+(?:מפורש|ברור|קובע\s+במפורש)',
    r'(?:אין|לא)\s+(?:חולק|מחלוקת)',
    r'(?:מוסכם|מוסכמת)\s+(?:על|בין)',
    r'תקדים\s+(?:מחייב|ברור)',
]

WEAK_INDICATORS = [
    r'(?:לא\s+)?הוכח(?:ה)?\s+(?:כדבעי|מספיק|כלל)',
    r'(?:ראיה|ראיות)\s+(?:חלש|דל|מועט)(?:ה|ות|ים)?',
    r'(?:אין|לא)\s+(?:ראיה|ראיות|הוכחה)',
    r'(?:ספק|ספקות|מפוקפק)',
    r'(?:לא\s+ברור|עמום|מעורפל)',
    r'(?:בניגוד|סותר)\s+(?:ל|את)',
    r'(?:אין|לא)\s+(?:תקדים|הלכה)',
]

RISK_PROCEDURAL = [
    r'(?:התיישנות|התיישנ)',
    r'(?:מועד|מועדים)\s+(?:חלף|חלפו|עברו)',
    r'(?:איחור|באיחור)',
    r'(?:סמכות|סמכות\s+עניינית)',
    r'(?:חוסר|היעדר)\s+(?:יריבות|מעמד)',
    r'(?:מעשה\s+בית\s+דין|השתק)',
]

RISK_EVIDENTIAL = [
    r'(?:נטל\s+ההוכחה|נטל)',
    r'(?:עד|עדות)\s+(?:יחיד|בודד)',
    r'(?:ראיה\s+)?נסיבתית',
    r'(?:לא\s+)?(?:אמינ|מהימנ)(?:ה|ות|ים)?',
    r'(?:סתירה|סתירות)',
]


def _assess_argument_strength(arg: str, full_text: str) -> ArgumentAssessment:
    """Assess strength of a single argument based on text patterns."""
    # Search both the argument itself and surrounding context in full_text
    # Find argument context in the full text (±500 chars around it)
    arg_pos = full_text.find(arg[:80]) if len(arg) > 10 else -1
    if arg_pos >= 0:
        context = full_text[max(0, arg_pos - 500):arg_pos + len(arg) + 500]
    else:
        context = arg  # fallback to the argument text alone

    strong_count = sum(1 for p in STRONG_INDICATORS if re.search(p, context, re.IGNORECASE))
    weak_count = sum(1 for p in WEAK_INDICATORS if re.search(p, context, re.IGNORECASE))

    # Also check the argument text itself for indicators
    strong_count += sum(1 for p in STRONG_INDICATORS if re.search(p, arg, re.IGNORECASE))
    weak_count += sum(1 for p in WEAK_INDICATORS if re.search(p, arg, re.IGNORECASE))

    # Determine strength
    if strong_count > weak_count + 1:
        strength = "strong"
        score = 0.8
    elif weak_count > strong_count + 1:
        strength = "weak"
        score = 0.3
    elif strong_count > 0 or weak_count > 0:
        strength = "moderate"
        score = 0.5
    else:
        strength = "unknown"
        score = 0.5

    return ArgumentAssessment(
        argument=arg,
        strength=strength,
        strength_score=score,
    )


def _identify_risks(text: str, data: dict) -> list[RiskItem]:
    """Identify legal risks from the document text."""
    risks = []

    # Procedural risks
    for pattern in RISK_PROCEDURAL:
        if re.search(pattern, text, re.IGNORECASE):
            match = re.search(pattern, text, re.IGNORECASE)
            context = text[max(0, match.start() - 50):match.end() + 100].strip()
            risks.append(RiskItem(
                risk=f"סיכון פרוצדורלי: {context[:150]}",
                probability="medium",
                impact="high",
                risk_score=0.6,
                category="procedural",
                mitigation="יש לבדוק מועדים ודרישות פרוצדורליות",
            ))
            break  # One per category

    # Evidential risks
    for pattern in RISK_EVIDENTIAL:
        if re.search(pattern, text, re.IGNORECASE):
            risks.append(RiskItem(
                risk="סיכון ראייתי: ייתכנו בעיות בבסיס הראייתי",
                probability="medium",
                impact="high",
                risk_score=0.6,
                category="evidential",
                mitigation="יש לחזק את בסיס הראיות",
            ))
            break

    # Timeline risks
    events = data.get("timeline_events", [])
    if events:
        risks.append(RiskItem(
            risk="יש לשים לב ללוחות זמנים – מועדים פרוצדורליים",
            probability="medium",
            impact="medium",
            risk_score=0.4,
            category="procedural",
            mitigation="יש לסמן את כל המועדים ביומן",
        ))

    # Quality risk
    quality = data.get("text_quality", {})
    if quality and quality.get("quality_score", 1) < 0.5:
        risks.append(RiskItem(
            risk="איכות חילוץ הטקסט נמוכה – ייתכנו פרטים חסרים",
            probability="high",
            impact="low",
            risk_score=0.3,
            category="substantive",
            mitigation="מומלץ לעיין ידנית במסמך המקורי",
        ))

    return risks


def _generate_strategic_options(data: dict) -> list[StrategicOption]:
    """Generate basic strategic options based on document type."""
    doc_type = data.get("detected_doc_type", "")
    llm = data.get("llm_analysis") or {}
    decision = llm.get("decision", "")

    options = []

    negative_words = ["נדח", "נדחה", "נדחית", "לדחות"]
    positive_words = ["מתקבל", "התקבל", "נעתר"]

    is_negative = any(w in decision for w in negative_words)
    is_positive = any(w in decision for w in positive_words)

    if doc_type == "פסק_דין" and is_negative:
        options.append(StrategicOption(
            strategy="הגשת ערעור",
            pros=["אפשרות לשנות את ההחלטה", "ערכאה גבוהה יותר תבחן מחדש"],
            cons=["עלות נוספת", "לוקח זמן", "לא בטוח שיתקבל"],
            estimated_duration="6-18 חודשים",
            estimated_cost_level="high",
        ))
        options.append(StrategicOption(
            strategy="קבלת פסק הדין ומשא ומתן",
            pros=["חיסכון בעלויות", "סיום מהיר", "וודאות"],
            cons=["אין סיכוי לשינוי", "ייתכן הפסד"],
            estimated_duration="1-3 חודשים",
            estimated_cost_level="low",
        ))
    elif doc_type == "פסק_דין" and is_positive:
        options.append(StrategicOption(
            strategy="אכיפת פסק הדין",
            pros=["מימוש הזכות שנפסקה", "בסיס משפטי חזק"],
            cons=["ייתכן ערעור מהצד השני"],
            recommended=True,
            estimated_duration="1-6 חודשים",
            estimated_cost_level="medium",
        ))
    elif doc_type in ("כתב_תביעה",):
        options.append(StrategicOption(
            strategy="הגשת כתב הגנה מפורט",
            pros=["הגנה על הזכויות", "הצגת העמדה"],
            cons=["עלויות ניהול תיק"],
            recommended=True,
            estimated_duration="30 יום",
            estimated_cost_level="medium",
        ))
        options.append(StrategicOption(
            strategy="משא ומתן לפשרה",
            pros=["חיסכון בעלויות", "סיום מהיר", "שליטה בתוצאה"],
            cons=["ויתור חלקי", "לא תמיד אפשרי"],
            estimated_duration="1-3 חודשים",
            estimated_cost_level="low",
        ))

    if not options:
        options.append(StrategicOption(
            strategy="ייעוץ מעמיק עם עורך דין",
            pros=["קבלת תמונה מלאה", "אסטרטגיה מותאמת"],
            cons=["עלות ייעוץ"],
            recommended=True,
            estimated_duration="שבוע",
            estimated_cost_level="low",
        ))

    return options


# ===================================================================
#  PUBLIC API
# ===================================================================

def analyze_risk(data: dict) -> RiskAnalysis:
    """
    Perform rule-based risk analysis on an analyzed document.

    Args:
        data: Full analysis dict (from _full_analysis.json)

    Returns:
        RiskAnalysis with all assessments.
    """
    text = data.get("full_text", "")
    llm = data.get("llm_analysis") or {}

    # Assess each argument
    args = llm.get("key_arguments", [])
    assessments = [_assess_argument_strength(arg, text) for arg in args]

    # Identify risks
    risks = _identify_risks(text, data)

    # Strategic options
    options = _generate_strategic_options(data)

    # Overall assessment
    if assessments:
        avg_score = sum(a.strength_score for a in assessments) / len(assessments)
        if avg_score > 0.65:
            overall = "strong"
        elif avg_score > 0.4:
            overall = "moderate"
        else:
            overall = "weak"
        success_prob = avg_score
    else:
        overall = "unknown"
        success_prob = 0.5

    # Risk level
    if risks:
        avg_risk = sum(r.risk_score for r in risks) / len(risks)
        risk_level = "high" if avg_risk > 0.6 else "medium" if avg_risk > 0.3 else "low"
    else:
        risk_level = "low"

    result = RiskAnalysis(
        file_name=data.get("file_name", ""),
        overall_strength=overall,
        success_probability=success_prob,
        overall_risk_level=risk_level,
        argument_assessments=assessments,
        risks=risks,
        strategic_options=options,
        key_actions=[s.strategy for s in options if s.recommended],
        confidence=0.5,  # Rule-based confidence
    )

    logger.info(
        "Risk analysis: strength=%s, success=%.0f%%, risks=%d, options=%d",
        overall, success_prob * 100, len(risks), len(options),
    )

    return result


def analyze_risk_with_llm(data: dict) -> RiskAnalysis:
    """
    LLM-enhanced risk analysis.
    """
    # Rule-based first
    result = analyze_risk(data)

    from src.config import cfg
    if not cfg.has_any_llm:
        return result

    from src.llm_analyzer import call_llm

    llm = data.get("llm_analysis") or {}

    system_prompt = """אתה עורך דין ישראלי מנוסה שמנתח סיכונים וחוזק טענות בתיק משפטי.

נתח את המסמך והחזר JSON בלבד:
{
  "overall_strength": "strong / moderate / weak",
  "success_probability": 0.65,
  "argument_assessments": [
    {
      "argument": "הטענה",
      "strength": "strong / moderate / weak",
      "strength_score": 0.7,
      "weaknesses": ["חולשה 1"],
      "counter_arguments": ["טענת נגד 1"],
      "recommendation": "המלצה"
    }
  ],
  "risks": [
    {
      "risk": "תיאור הסיכון",
      "probability": "high / medium / low",
      "impact": "high / medium / low",
      "mitigation": "איך להפחית"
    }
  ],
  "strategic_recommendation": "ההמלצה האסטרטגית המרכזית",
  "key_actions": ["פעולה 1", "פעולה 2"],
  "warnings": ["אזהרה 1"]
}"""

    user_prompt = f"""נתח סיכונים וחוזק טענות:

תקציר: {llm.get('summary_hebrew', 'לא זמין')}
טענות מרכזיות: {', '.join(llm.get('key_arguments', []))}
הנמקה: {llm.get('court_reasoning', 'לא זמין')}
החלטה: {llm.get('decision', 'לא זמין')}
עקרונות: {', '.join(llm.get('legal_principles', []))}
"""

    try:
        raw, provider, model = call_llm(system_prompt, user_prompt)
        from src.llm_analyzer import strip_llm_json
        clean = strip_llm_json(raw)

        llm_data = json.loads(clean)

        # Enrich with LLM results
        result.overall_strength = llm_data.get("overall_strength", result.overall_strength)
        result.success_probability = float(llm_data.get("success_probability", result.success_probability))
        result.primary_recommendation = llm_data.get("strategic_recommendation", "")
        result.warnings = llm_data.get("warnings", [])
        result.key_actions = llm_data.get("key_actions", result.key_actions)

        # Merge argument assessments from LLM
        for llm_arg in llm_data.get("argument_assessments", []):
            assessment = ArgumentAssessment(
                argument=llm_arg.get("argument", ""),
                strength=llm_arg.get("strength", "unknown"),
                strength_score=float(llm_arg.get("strength_score", 0.5)),
                weaknesses=llm_arg.get("weaknesses", []),
                counter_arguments=llm_arg.get("counter_arguments", []),
                recommendation=llm_arg.get("recommendation", ""),
            )
            result.argument_assessments.append(assessment)

        # Merge risks from LLM
        for llm_risk in llm_data.get("risks", []):
            prob_map = {"high": 0.8, "medium": 0.5, "low": 0.2}
            impact_map = {"high": 0.9, "medium": 0.5, "low": 0.2}
            prob = llm_risk.get("probability", "medium")
            impact = llm_risk.get("impact", "medium")
            risk_score = prob_map.get(prob, 0.5) * impact_map.get(impact, 0.5)

            result.risks.append(RiskItem(
                risk=llm_risk.get("risk", ""),
                probability=prob,
                impact=impact,
                risk_score=risk_score,
                mitigation=llm_risk.get("mitigation", ""),
                category="substantive",
            ))

        result.confidence = 0.8
        result.provider = provider
        result.model = model

        logger.info("LLM risk analysis complete via %s", provider)

    except Exception as e:
        logger.warning("LLM risk analysis failed: %s", e)

    return result


def risk_to_dict(result: RiskAnalysis) -> dict:
    """Convert RiskAnalysis to a serializable dict."""
    return {
        "file_name": result.file_name,
        "overall_strength": result.overall_strength,
        "success_probability": result.success_probability,
        "overall_risk_level": result.overall_risk_level,
        "argument_assessments": [
            {
                "argument": a.argument,
                "strength": a.strength,
                "strength_score": a.strength_score,
                "weaknesses": a.weaknesses,
                "counter_arguments": a.counter_arguments,
                "recommendation": a.recommendation,
            }
            for a in result.argument_assessments
        ],
        "risks": [
            {
                "risk": r.risk,
                "probability": r.probability,
                "impact": r.impact,
                "risk_score": r.risk_score,
                "mitigation": r.mitigation,
                "category": r.category,
            }
            for r in result.risks
        ],
        "strategic_options": [
            {
                "strategy": s.strategy,
                "pros": s.pros,
                "cons": s.cons,
                "recommended": s.recommended,
                "estimated_duration": s.estimated_duration,
                "estimated_cost_level": s.estimated_cost_level,
            }
            for s in result.strategic_options
        ],
        "primary_recommendation": result.primary_recommendation,
        "key_actions": result.key_actions,
        "warnings": result.warnings,
        "confidence": result.confidence,
        "provider": result.provider,
    }
