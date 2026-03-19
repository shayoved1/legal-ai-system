"""
Ratio Decidendi Extractor – חילוץ הרציו מפסקי דין.

Identifies and extracts:
  - Ratio decidendi (הרציו) – the binding legal principle
  - Obiter dictum (אמרות אגב) – non-binding judicial commentary
  - Holdings (ההחלטה) – the operative decision
  - Dissenting opinions (דעת מיעוט)
  - Applied vs distinguished precedents
  - The logical chain of reasoning
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("LegalAgent.Ratio")


# ===================================================================
#  DATA STRUCTURES
# ===================================================================

@dataclass
class RatioParagraph:
    """A paragraph classified as part of the ratio or obiter."""
    text: str
    classification: str  # "ratio" | "obiter" | "holding" | "dissent" | "background" | "procedural"
    confidence: float = 0.0
    reasoning_type: str = ""  # "rule_application" | "analogy" | "policy" | "interpretation" | "balancing"
    legal_principles: list[str] = field(default_factory=list)
    cited_precedents: list[str] = field(default_factory=list)


@dataclass
class RatioResult:
    """Complete ratio analysis of a legal document."""
    # Core extracted ratio
    ratio_decidendi: str = ""
    ratio_paragraphs: list[RatioParagraph] = field(default_factory=list)
    # The binding legal principle in one sentence
    binding_principle: str = ""
    # Obiter dicta
    obiter_dicta: list[str] = field(default_factory=list)
    # Holdings / operative decisions
    holdings: list[str] = field(default_factory=list)
    # Dissenting opinions
    dissenting_opinions: list[str] = field(default_factory=list)
    # Legal reasoning chain
    reasoning_chain: list[str] = field(default_factory=list)
    # Applied precedents (distinguished vs followed)
    followed_precedents: list[str] = field(default_factory=list)
    distinguished_precedents: list[str] = field(default_factory=list)
    # Reasoning methodology
    reasoning_type: str = ""  # primary methodology used
    # Confidence in extraction
    confidence: float = 0.0


# ===================================================================
#  PATTERN LIBRARIES – Israeli Legal Indicators
# ===================================================================

# Markers that indicate the ratio / core reasoning section
RATIO_INDICATORS = [
    r'העיקרון\s+המשפטי\s+ה(?:מרכזי|עיקרי)',
    r'ההלכה\s+(?:שנפסקה|שנקבעה|היא)',
    r'הכלל\s+(?:הוא|המשפטי)',
    r'העקרון\s+(?:הוא|המנחה)',
    r'נקבע\s+כי',
    r'קבע(?:נו)?\s+כי',
    r'(?:אני|אנו)\s+קובע(?:ים|ת)?\s+כי',
    r'המסקנה\s+(?:היא|המשפטית)',
    r'לפיכך\s+(?:אני|אנו)\s+(?:קובע|פוסק)',
    r'מכאן\s+(?:שיש|עולה|נובע)',
    r'מהאמור\s+(?:לעיל|עולה)',
    r'סיכומו\s+של\s+דבר',
    r'התוצאה\s+(?:היא|המתחייבת)',
    r'דין\s+ה(?:ערעור|תביעה|בקשה)',
    r'(?:לסיכום|לסכם)',
    r'(?:נמצא|עולה)\s+כי\s+(?:יש|אין)',
    r'הנני\s+(?:קובע|פוסק|מחליט)',
    r'בית\s+(?:ה)?משפט\s+(?:קבע|פסק|החליט)',
]

# Markers for obiter dictum
OBITER_INDICATORS = [
    r'למעלה\s+מן\s+(?:הצורך|הדרוש|הנדרש)',
    r'אעיר\s+(?:כי|עוד)',
    r'(?:אוסיף|נוסיף)\s+(?:ואעיר|ואומר|כי)',
    r'למען\s+(?:הסדר|השלמות)',
    r'בשולי\s+(?:הדברים|פסק)',
    r'(?:הערה|הארה)\s+(?:נוספת|לסיום)',
    r'(?:אגב|דרך\s+אגב)',
    r'אף\s+שאין\s+(?:צורך|הכרח)',
    r'מעבר\s+לנדרש',
    r'(?:ברצוני|אבקש)\s+להוסיף',
    r'(?:אציין|נציין)\s+(?:כי|עוד)',
    r'(?:ייאמר|יצוין)\s+(?:כי|עוד)',
    r'הגם\s+שאין\s+(?:זה|הדבר)\s+(?:נדרש|נחוץ)',
]

# Markers for holdings / operative decisions
HOLDING_INDICATORS = [
    r'(?:לפיכך|אשר\s+על\s+כן)',
    r'(?:אני|אנו)\s+מחליט(?:ים)?',
    r'(?:אני|אנו)\s+(?:פוסק|מורה)(?:ים)?',
    r'ניתן\s+(?:בזה|בזאת)\s+(?:פסק\s+דין|צו|החלטה)',
    r'(?:התביעה|הערעור|הבקשה)\s+(?:מתקבל|נדח)(?:ת|ים)?',
    r'הנתבע(?:ת|ים)?\s+(?:ישלם|ישלמו|ת?שלם)',
    r'(?:אני|אנו)\s+מחייב(?:ים)?',
    r'(?:אני|אנו)\s+מזכ(?:ה|ים)',
    r'ניתן\s+(?:צו|פסק\s+דין)',
    r'(?:הוחלט|נפסק)\s+כאמור',
    r'סוף\s+דבר',
]

# Markers for dissenting opinions
DISSENT_INDICATORS = [
    r'דעת\s+(?:ה)?מיעוט',
    r'(?:אני|הנני)\s+(?:חולק|מתנגד)',
    r'בדעת\s+מיעוט',
    r'(?:להשקפתי|לדעתי)\s+(?:יש|אין|היה)',
    r'(?:אני|הנני)\s+סבור(?:ה)?\s+(?:כי|אחרת)',
    r'חבר(?:תי|י)\s+(?:השופט|השופטת)',
    r'בניגוד\s+לעמדת\s+(?:חבר|רוב)',
]

# Precedent handling markers
FOLLOW_PRECEDENT = [
    r'בהתאם\s+ל(?:הלכת|פסיקת)',
    r'כפי\s+שנקבע\s+ב',
    r'(?:בעקבות|על\s+פי)\s+(?:הלכת|פסק\s+הדין)',
    r'(?:כפי|כמו)\s+שנפסק\s+ב',
    r'(?:נסמך|מסתמך)\s+על',
    r'(?:בהסתמך|בהישענות)\s+על',
    r'ההלכה\s+(?:שנפסקה|שנקבעה)\s+ב',
]

DISTINGUISH_PRECEDENT = [
    r'(?:שונה|נבדל)\s+(?:מ|מן)\s+(?:המקרה|העניין)',
    r'(?:אבחנ|להבחין)\s+(?:מ|בין)',
    r'(?:אין|לא)\s+(?:להחיל|להקיש|ניתן\s+להקיש)',
    r'(?:בשונה|בניגוד|שלא\s+כ)מו?\s+(?:ב|שנקבע)',
    r'(?:לא\s+חל|אינו\s+חל)\s+(?:בענייננו|במקרה\s+(?:דנן|זה))',
    r'(?:יש\s+לאבחן|ניתן\s+לאבחן)',
]

# Reasoning methodology markers
REASONING_TYPES = {
    "rule_application": [
        r'(?:על\s+פי|לפי|בהתאם\s+ל)\s+(?:סעיף|חוק|תקנ)',
        r'(?:הוראת|הוראות)\s+(?:סעיף|החוק)',
        r'(?:תחולת|החלת)\s+(?:סעיף|החוק)',
    ],
    "analogy": [
        r'(?:בדומה|באנלוגיה)\s+(?:ל|אל)',
        r'(?:ניתן\s+)?להקיש\s+(?:מ|מן)',
        r'(?:כשם|כמו)\s+ש',
        r'(?:בהשוואה|בהקבלה)\s+(?:ל|אל)',
    ],
    "policy": [
        r'(?:תכלית|מטרת)\s+(?:ה)?(?:חוק|חקיקה)',
        r'(?:שיקולי|שיקול)\s+(?:מדיניות|ציבורי)',
        r'(?:אינטרס|טובת)\s+(?:ה)?ציבור',
        r'(?:ערכים|עקרונות)\s+(?:חברתי|יסוד)',
        r'(?:פרשנות\s+)?תכליתית',
    ],
    "interpretation": [
        r'(?:פרשנות|פירוש)\s+(?:ה)?(?:חוק|סעיף|הוראה)',
        r'(?:לשון|תכלית)\s+(?:ה)?(?:חוק|סעיף)',
        r'(?:הפרשנות|המשמעות)\s+(?:הנכונה|הראויה)',
        r'(?:מבחינה\s+)?(?:לשונית|תכליתית|היסטורית)',
    ],
    "balancing": [
        r'(?:איזון|שקילת)\s+(?:בין|של)',
        r'(?:מאזן|שוקל)\s+(?:בין|את)',
        r'(?:מידתיות|מבחן\s+המידתיות)',
        r'(?:זכויות\s+)?(?:מתנגשות|נוגדות)',
        r'(?:העדפת|העדיפות)\s+(?:של|בין)',
    ],
}


# ===================================================================
#  EXTRACTION ENGINE
# ===================================================================

def _split_into_paragraphs(text: str) -> list[str]:
    """Split text into meaningful paragraphs."""
    # Split on double newlines or numbered paragraphs
    raw = re.split(r'\n\s*\n|\n(?=\d+\.)', text)
    paragraphs = []
    for p in raw:
        p = p.strip()
        if len(p) > 30:  # Skip very short fragments
            paragraphs.append(p)
    return paragraphs


def _score_paragraph(text: str, patterns: list[str]) -> float:
    """Score how many patterns match in a text fragment."""
    score = 0
    for pattern in patterns:
        if re.search(pattern, text, re.IGNORECASE):
            score += 1
    return score


def _classify_paragraph(text: str) -> tuple[str, float, str]:
    """
    Classify a paragraph as ratio / obiter / holding / dissent / background.

    Returns (classification, confidence, reasoning_type)
    """
    scores = {
        "ratio": _score_paragraph(text, RATIO_INDICATORS),
        "obiter": _score_paragraph(text, OBITER_INDICATORS),
        "holding": _score_paragraph(text, HOLDING_INDICATORS),
        "dissent": _score_paragraph(text, DISSENT_INDICATORS),
    }

    max_type = max(scores, key=scores.get)
    max_score = scores[max_type]

    if max_score == 0:
        return "background", 0.2, ""

    total = sum(scores.values())
    confidence = max_score / total if total > 0 else 0

    # Determine reasoning type
    reasoning_type = ""
    for rtype, patterns in REASONING_TYPES.items():
        if _score_paragraph(text, patterns) > 0:
            reasoning_type = rtype
            break

    return max_type, min(confidence, 1.0), reasoning_type


def _extract_principles(text: str) -> list[str]:
    """Extract stated legal principles from text."""
    principles = []

    # Patterns for explicit principle statements
    principle_patterns = [
        r'(?:העיקרון|הכלל|ההלכה)\s+(?:הוא|היא|המשפטי[ת]?)\s*[:–-]?\s*(.{20,200}?)(?:\.|$)',
        r'נקבע\s+כי\s+(.{20,200}?)(?:\.|$)',
        r'(?:אני|אנו)\s+קובע(?:ים)?\s+כי\s+(.{20,200}?)(?:\.|$)',
        r'(?:יש\s+לקבוע|נקבע)\s+(?:את\s+)?(?:ה)?(?:עיקרון|כלל|הלכה)\s+(?:לפיו|לפיה|ש)\s*(.{20,200}?)(?:\.|$)',
        r'(?:המבחן|הקריטריון)\s+(?:הוא|היא)\s*[:–-]?\s*(.{20,200}?)(?:\.|$)',
    ]

    for pattern in principle_patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            principle = match.group(1).strip()
            if len(principle) > 15:
                principles.append(principle)

    return principles


def _extract_precedent_handling(text: str) -> tuple[list[str], list[str]]:
    """Extract how precedents are handled – followed vs distinguished."""
    followed = []
    distinguished = []

    # Followed precedents
    for pattern in FOLLOW_PRECEDENT:
        for match in re.finditer(pattern + r'\s*(.{10,150}?)(?:\.|;|$)', text, re.IGNORECASE):
            followed.append(match.group(0).strip())

    # Distinguished precedents
    for pattern in DISTINGUISH_PRECEDENT:
        for match in re.finditer(pattern + r'\s*(.{10,150}?)(?:\.|;|$)', text, re.IGNORECASE):
            distinguished.append(match.group(0).strip())

    return followed, distinguished


def _determine_primary_reasoning(paragraphs: list[RatioParagraph]) -> str:
    """Determine the primary reasoning methodology used."""
    type_counts = {}
    for p in paragraphs:
        if p.reasoning_type:
            type_counts[p.reasoning_type] = type_counts.get(p.reasoning_type, 0) + 1
    if type_counts:
        return max(type_counts, key=type_counts.get)
    return "unknown"


REASONING_TYPE_NAMES = {
    "rule_application": "החלת כלל (יישום חוק/תקנה)",
    "analogy": "היקש/אנלוגיה",
    "policy": "שיקולי מדיניות",
    "interpretation": "פרשנות (לשונית/תכליתית)",
    "balancing": "איזון זכויות/אינטרסים",
    "unknown": "לא זוהה",
}


# ===================================================================
#  PUBLIC API
# ===================================================================

def extract_ratio(text: str) -> RatioResult:
    """
    Extract ratio decidendi, obiter dicta, holdings, and reasoning chain
    from a court ruling text.

    Args:
        text: Full text of a court ruling (Hebrew).

    Returns:
        RatioResult with all extracted components.
    """
    if not text or len(text) < 100:
        return RatioResult()

    paragraphs = _split_into_paragraphs(text)
    classified: list[RatioParagraph] = []

    ratio_texts = []
    obiter_texts = []
    holding_texts = []
    dissent_texts = []
    all_principles = []
    all_followed = []
    all_distinguished = []

    for para_text in paragraphs:
        classification, confidence, reasoning_type = _classify_paragraph(para_text)
        principles = _extract_principles(para_text)
        followed, distinguished = _extract_precedent_handling(para_text)

        rp = RatioParagraph(
            text=para_text[:500],  # Limit stored text
            classification=classification,
            confidence=confidence,
            reasoning_type=reasoning_type,
            legal_principles=principles,
            cited_precedents=followed + distinguished,
        )
        classified.append(rp)

        if classification == "ratio" and confidence > 0.3:
            ratio_texts.append(para_text)
            all_principles.extend(principles)
        elif classification == "obiter":
            obiter_texts.append(para_text[:300])
        elif classification == "holding":
            holding_texts.append(para_text[:300])
        elif classification == "dissent":
            dissent_texts.append(para_text[:300])

        all_followed.extend(followed)
        all_distinguished.extend(distinguished)

    # Build the ratio – combine the ratio paragraphs
    ratio_text = "\n\n".join(ratio_texts) if ratio_texts else ""

    # Build reasoning chain from ratio paragraphs
    reasoning_chain = []
    for rp in classified:
        if rp.classification == "ratio" and rp.confidence > 0.3:
            # Extract the first substantial sentence
            sentences = re.split(r'[.;]', rp.text)
            for s in sentences:
                s = s.strip()
                if len(s) > 20:
                    reasoning_chain.append(s[:200])
                    break

    # Determine binding principle (the highest-confidence ratio paragraph)
    binding = ""
    if all_principles:
        binding = all_principles[0]
    elif ratio_texts:
        # Take the first clear ratio sentence
        for rt in ratio_texts:
            sentences = re.split(r'[.]', rt)
            for s in sentences:
                s = s.strip()
                if len(s) > 30:
                    binding = s[:300]
                    break
            if binding:
                break

    # Overall confidence
    ratio_paras = [p for p in classified if p.classification == "ratio"]
    avg_conf = sum(p.confidence for p in ratio_paras) / len(ratio_paras) if ratio_paras else 0.0
    has_ratio = len(ratio_paras) > 0
    has_holding = len(holding_texts) > 0
    overall_conf = min(avg_conf * (0.7 if has_ratio else 0.3) + (0.3 if has_holding else 0.0), 1.0)

    primary_reasoning = _determine_primary_reasoning(classified)

    result = RatioResult(
        ratio_decidendi=ratio_text[:3000],
        ratio_paragraphs=classified,
        binding_principle=binding,
        obiter_dicta=obiter_texts[:10],
        holdings=holding_texts[:10],
        dissenting_opinions=dissent_texts[:5],
        reasoning_chain=reasoning_chain[:15],
        followed_precedents=list(dict.fromkeys(all_followed))[:20],
        distinguished_precedents=list(dict.fromkeys(all_distinguished))[:20],
        reasoning_type=REASONING_TYPE_NAMES.get(primary_reasoning, primary_reasoning),
        confidence=overall_conf,
    )

    logger.info(
        "Ratio extraction: %d ratio paras, %d obiter, %d holdings, %d dissent, type=%s, conf=%.0f%%",
        len(ratio_paras), len(obiter_texts), len(holding_texts),
        len(dissent_texts), primary_reasoning, overall_conf * 100,
    )

    return result


def extract_ratio_with_llm(text: str, file_name: str = "") -> dict:
    """
    Use LLM for deep ratio extraction when available.
    Falls back to rule-based extraction.

    Returns dict with ratio analysis.
    """
    from src.config import cfg

    # Always do rule-based extraction first
    rule_based = extract_ratio(text)

    if not cfg.has_any_llm:
        return _ratio_to_dict(rule_based)

    # LLM-enhanced extraction
    from src.llm_analyzer import call_llm
    import json

    prompt_system = """אתה מומחה לניתוח פסקי דין ישראליים. עליך לחלץ את הרציו (ratio decidendi) – העיקרון המשפטי המחייב שנקבע בפסק הדין.

החזר JSON בלבד עם המבנה:
{
  "ratio_decidendi": "הרציו – העיקרון המשפטי המרכזי שנקבע (2-3 משפטים)",
  "binding_principle": "העיקרון המחייב במשפט אחד",
  "obiter_dicta": ["אמרת אגב 1", "אמרת אגב 2"],
  "holdings": ["החלטה אופרטיבית 1", "החלטה 2"],
  "dissent_summary": "תמצית דעת המיעוט (אם קיימת)",
  "reasoning_methodology": "אחד מ: החלת_כלל | היקש | שיקולי_מדיניות | פרשנות | איזון_זכויות",
  "reasoning_chain": ["שלב 1 בהנמקה", "שלב 2", "שלב 3"],
  "followed_precedents": ["תקדים שנעקב 1"],
  "distinguished_precedents": ["תקדים שאובחן 1"],
  "practical_implications": "המשמעות המעשית של הפסיקה",
  "confidence": 0.85
}"""

    truncated = text[:10000]
    user_prompt = f"שם הקובץ: {file_name}\n\nנתח את הרציו של פסק הדין הבא:\n{truncated}"

    try:
        raw, provider, model = call_llm(prompt_system, user_prompt)
        # Parse JSON
        from src.llm_analyzer import strip_llm_json
        clean = strip_llm_json(raw)
        llm_data = json.loads(clean)

        # Merge with rule-based
        merged = _ratio_to_dict(rule_based)
        merged["llm_ratio"] = llm_data.get("ratio_decidendi", "")
        merged["llm_binding_principle"] = llm_data.get("binding_principle", "")
        merged["llm_reasoning_chain"] = llm_data.get("reasoning_chain", [])
        merged["practical_implications"] = llm_data.get("practical_implications", "")
        merged["llm_confidence"] = llm_data.get("confidence", 0)

        # Use LLM result if rule-based was weak
        if not merged["binding_principle"] and llm_data.get("binding_principle"):
            merged["binding_principle"] = llm_data["binding_principle"]
        if not merged["ratio_decidendi"] and llm_data.get("ratio_decidendi"):
            merged["ratio_decidendi"] = llm_data["ratio_decidendi"]
        if llm_data.get("dissent_summary"):
            merged["dissent_summary"] = llm_data["dissent_summary"]

        merged["provider"] = provider
        merged["model"] = model

        return merged

    except Exception as e:
        logger.warning("LLM ratio extraction failed: %s – using rule-based only", e)
        return _ratio_to_dict(rule_based)


def _ratio_to_dict(result: RatioResult) -> dict:
    """Convert RatioResult to a dict."""
    return {
        "ratio_decidendi": result.ratio_decidendi,
        "binding_principle": result.binding_principle,
        "obiter_dicta": result.obiter_dicta,
        "holdings": result.holdings,
        "dissenting_opinions": result.dissenting_opinions,
        "reasoning_chain": result.reasoning_chain,
        "followed_precedents": result.followed_precedents,
        "distinguished_precedents": result.distinguished_precedents,
        "reasoning_type": result.reasoning_type,
        "confidence": result.confidence,
        "paragraph_count": len(result.ratio_paragraphs),
        "ratio_paragraph_count": len([p for p in result.ratio_paragraphs if p.classification == "ratio"]),
    }
