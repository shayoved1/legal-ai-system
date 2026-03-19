"""
Client Explanation Generator – פלט הסבר ללקוח.

Produces plain-language explanations for non-lawyer clients:
  - Translates legal jargon to simple Hebrew
  - Explains what happened, what was decided, and what it means
  - Generates "bottom line" summary
  - Creates client-ready documents (simple language, clear structure)
  - Risk/opportunity explanation in plain terms
  - Next steps recommendations

Designed for Israeli legal practice where lawyers need to
communicate complex rulings to their clients clearly.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger("LegalAgent.ClientReport")


# ===================================================================
#  JARGON DICTIONARY – Legal Hebrew to Plain Hebrew
# ===================================================================

JARGON_MAP = {
    # Court-related
    "פסק דין": "החלטה של בית המשפט",
    "פסיקה": "החלטת בית המשפט",
    "תקדים": "החלטה קודמת שמשמשת כדוגמה",
    "רציו": "הסיבה המרכזית להחלטה",
    "אובייטר דיקטום": "הערה של השופט שאינה חלק מההחלטה הרשמית",
    "אמרת אגב": "הערה של השופט שאינה מחייבת",
    "דעת מיעוט": "עמדה של שופט/ים שלא הסכימו עם הרוב",
    "דעת רוב": "עמדת רוב השופטים",

    # Procedural
    "כתב תביעה": "המסמך שבו מגישים תביעה לבית המשפט",
    "כתב הגנה": "תשובת הנתבע לתביעה",
    "סיכומים": "המסמך האחרון שמגישים לשופט לפני שמחליט",
    "ערעור": "פנייה לבית משפט גבוה יותר לשנות החלטה",
    "סעד": "מה שמבקשים מבית המשפט",
    "סעד זמני": "הגנה דחופה עד שבית המשפט יחליט סופית",
    "צו מניעה": "הוראה של בית המשפט שאוסרת לעשות משהו",
    "צו עשה": "הוראה של בית המשפט שמחייבת לעשות משהו",
    "עיכוב ביצוע": "השהיית החלטה עד שהערעור ייבחן",
    "מחיקה": "הוצאת התביעה מבית המשפט (ניתן להגיש שוב)",
    "דחייה": "דחיית התביעה (לא ניתן להגיש שוב באותו נושא)",
    "התיישנות": "עברו יותר מדי שנים ולא ניתן לתבוע",

    # Evidence
    "נטל ההוכחה": "מי צריך להוכיח את הטענות שלו",
    "ראיה": "הוכחה שמציגים לבית המשפט",
    "חזקה": "הנחה שבית המשפט מקבל אלא אם מוכיחים אחרת",
    "מאזן ההסתברויות": "הצד שהסיפור שלו משכנע יותר – מנצח",
    "מעבר לספק סביר": "רמת ההוכחה הגבוהה בפלילי – כמעט ודאי",

    # Tort law
    "רשלנות": "התנהגות בלתי זהירה שגרמה נזק",
    "חובת זהירות": "חובה להיזהר שלא לפגוע באחרים",
    "גרימת נזק": "פעולה שגרמה לנזק",
    "קשר סיבתי": "קשר ישיר בין הפעולה לנזק",
    "אשם תורם": "חלק מהאשמה על הנפגע עצמו",
    "פיצויים": "כסף שהצד שהפסיד מקבל כפיצוי",

    # Contract law
    "הפרה": "אי-קיום הסכם",
    "הפרה יסודית": "הפרה חמורה של ההסכם",
    "ביטול חוזה": "ביטול ההסכם בגלל הפרה או פגם",
    "תניית פיצויים": "סעיף בחוזה שקובע מראש כמה משלמים על הפרה",
    "תום לב": "חובה לנהוג ביושר",
    "עושק": "ניצול מצב חולשה של הצד השני",
    "כפייה": "אילוץ לחתום על הסכם",
    "טעות": "טעות שגרמה לחתום על משהו אחר ממה שהתכוונו",

    # Administrative
    "עתירה": "פנייה לבית המשפט נגד החלטה של רשות",
    "שיקול דעת": "חופש ההחלטה של הרשות",
    "סבירות": "האם ההחלטה הגיונית",
    "מידתיות": "האם ההחלטה לא מוגזמת ביחס למטרה",
    "חובת הנמקה": "חובת הרשות להסביר למה החליטה כך",
    "שימוע": "זכות לשמוע את הצד השני לפני החלטה",

    # General
    "עילה": "הסיבה המשפטית לתביעה",
    "עילת תביעה": "הבסיס המשפטי להגשת התביעה",
    "סמכות": "הרשאה לטפל בנושא",
    "סמכות עניינית": "איזה בית משפט מוסמך לטפל",
    "סמכות מקומית": "באיזה מקום בארץ יתנהל הדיון",
    "הוצאות משפט": "תשלום עבור ניהול התיק",
    "שכר טרחה": "תשלום לעורך הדין",
}


# ===================================================================
#  DATA STRUCTURES
# ===================================================================

@dataclass
class ClientExplanation:
    """A client-ready explanation."""
    # Metadata
    file_name: str = ""
    generated_for: str = ""  # client name/reference

    # Plain-language sections
    what_is_this: str = ""     # "מה זה המסמך הזה?"
    what_happened: str = ""    # "מה קרה?"
    what_decided: str = ""     # "מה הוחלט?"
    what_it_means: str = ""    # "מה זה אומר בשבילך?"
    bottom_line: str = ""      # "שורה תחתונה"
    next_steps: list[str] = field(default_factory=list)  # "מה עושים עכשיו?"
    risks: list[str] = field(default_factory=list)
    opportunities: list[str] = field(default_factory=list)
    timeline_summary: str = ""
    cost_implications: str = ""

    # Original technical summary (for lawyer reference)
    technical_summary: str = ""
    confidence: float = 0.0
    provider: str = ""
    model: str = ""


# ===================================================================
#  JARGON TRANSLATION
# ===================================================================

def translate_jargon(text: str) -> str:
    """
    Replace legal jargon with plain-language equivalents.
    Preserves the original term in parentheses for reference.
    """
    result = text
    for jargon, plain in sorted(JARGON_MAP.items(), key=lambda x: len(x[0]), reverse=True):
        # Only replace if the jargon appears as a standalone term
        pattern = re.compile(re.escape(jargon), re.IGNORECASE)
        if pattern.search(result):
            result = pattern.sub(f"{plain} ({jargon})", result, count=1)
    return result


def simplify_text(text: str) -> str:
    """
    Simplify a text for client readability:
    - Replace jargon
    - Shorten sentences
    - Remove overly technical language
    """
    # First pass: translate known jargon
    simplified = translate_jargon(text)

    # Remove section references that mean nothing to clients
    simplified = re.sub(r'סעיף\s+\d+\([א-ת]\)\s*(?:ל|של)\s*', '', simplified)

    # Replace formal legal phrasing with simple phrasing
    replacements = [
        (r'הנני מורה', 'אני מחליט'),
        (r'מן הדין', 'צריך'),
        (r'בהתאם לאמור', 'כמו שכתוב'),
        (r'מכל האמור לעיל', 'מכל מה שנאמר'),
        (r'בנסיבות העניין', 'במקרה הזה'),
        (r'העובדות שאינן שנויות במחלוקת', 'העובדות שכולם מסכימים עליהן'),
        (r'לא הוכחה', 'לא הוכח'),
        (r'הוכחה כדבעי', 'הוכח מספיק'),
    ]

    for pattern, replacement in replacements:
        simplified = re.sub(pattern, replacement, simplified)

    return simplified


# ===================================================================
#  RULE-BASED EXPLANATION GENERATOR
# ===================================================================

def _generate_what_is_this(data: dict) -> str:
    """Generate 'what is this document' in plain language."""
    doc_type = data.get("detected_doc_type", "")
    llm = data.get("llm_analysis") or {}
    meta = llm.get("metadata", {})

    type_explanations = {
        "פסק_דין": "זהו פסק דין – החלטה סופית של בית המשפט בתיק שלך.",
        "החלטה": "זוהי החלטה של בית המשפט – לא סופית, אבל חשובה לניהול התיק.",
        "כתב_תביעה": "זהו כתב תביעה – המסמך שבו הוגשה התביעה לבית המשפט.",
        "כתב_הגנה": "זהו כתב הגנה – התגובה של הצד השני לתביעה.",
        "חוזה": "זהו חוזה – הסכם משפטי מחייב בין הצדדים.",
        "הסכם": "זהו הסכם – מסמך שמסדיר את ההתחייבויות של הצדדים.",
        "ערעור": "זהו ערעור – פנייה לבית משפט גבוה יותר לשנות החלטה קודמת.",
        "בקשה": "זוהי בקשה – פנייה לבית המשפט לקבל החלטה מסוימת.",
        "סיכומים": "אלו סיכומים – המסמך האחרון לפני שהשופט מחליט.",
    }

    base = type_explanations.get(doc_type, "זהו מסמך משפטי.")

    court = meta.get("court_type", "")
    if court and court != "לא_מזוהה":
        court_names = {
            "עליון": "בית המשפט העליון (הערכאה הגבוהה ביותר)",
            "מחוזי": "בית המשפט המחוזי",
            "שלום": "בית משפט השלום",
            "עבודה": "בית הדין לעבודה",
            "משפחה": "בית המשפט לענייני משפחה",
        }
        base += f" ניתן ב{court_names.get(court, court)}."

    case_num = meta.get("case_number", "")
    if case_num:
        base += f" מספר תיק: {case_num}."

    return base


def _generate_what_happened(data: dict) -> str:
    """Generate 'what happened' in plain language."""
    llm = data.get("llm_analysis") or {}
    meta = llm.get("metadata", {})

    parts = []

    plaintiff = meta.get("plaintiff", "")
    defendant = meta.get("defendant", "")
    if plaintiff and defendant:
        parts.append(f"{plaintiff} הגיש/ה תביעה נגד {defendant}.")

    subject = meta.get("subject", "")
    if subject:
        parts.append(f"הנושא: {simplify_text(subject)}.")

    summary = llm.get("summary_hebrew", "")
    if summary:
        parts.append(simplify_text(summary))

    return " ".join(parts) if parts else "לא ניתן לחלץ את הפרטים המלאים."


def _generate_what_decided(data: dict) -> str:
    """Generate 'what was decided' in plain language."""
    llm = data.get("llm_analysis") or {}

    decision = llm.get("decision", "")
    result_text = (data.get("llm_analysis") or {}).get("metadata", {}).get("result", "")

    parts = []
    if decision:
        parts.append(simplify_text(decision))
    if result_text and result_text != decision:
        parts.append(simplify_text(result_text))

    return " ".join(parts) if parts else "ההחלטה לא חולצה מהמסמך."


def _generate_what_it_means(data: dict) -> str:
    """Generate 'what it means for you' in plain language."""
    llm = data.get("llm_analysis") or {}
    decision = llm.get("decision", "")

    # Analyze decision sentiment
    positive_words = ["מתקבל", "התקבל", "לקבל", "מזכה", "נעתר", "פיצויים"]
    negative_words = ["נדח", "נדחה", "מרשיע", "נדחית", "לדחות"]

    is_positive = any(w in decision for w in positive_words)
    is_negative = any(w in decision for w in negative_words)

    if is_positive:
        meaning = "ההחלטה חיובית מבחינתך – בית המשפט קיבל את העמדה."
    elif is_negative:
        meaning = "ההחלטה שלילית – בית המשפט דחה את הטענות. ייתכן שיש אפשרות לערער."
    else:
        meaning = "ההשלכות של ההחלטה דורשות ניתוח מעמיק יותר עם עורך הדין."

    # Add reasoning explanation
    reasoning = llm.get("court_reasoning", "")
    if reasoning:
        meaning += f"\n\nהסיבה להחלטה: {simplify_text(reasoning)}"

    return meaning


def _generate_bottom_line(data: dict) -> str:
    """Generate the 'bottom line' in one clear paragraph."""
    llm = data.get("llm_analysis") or {}
    decision = llm.get("decision", "")
    doc_type = data.get("detected_doc_type", "")

    if decision:
        return f"שורה תחתונה: {simplify_text(decision)}"
    elif doc_type in ("חוזה", "הסכם"):
        return "שורה תחתונה: זהו הסכם שיש לעיין בו בזהירות לפני חתימה. שים/י לב לסעיפי ביטול ולוחות זמנים."
    else:
        return "שורה תחתונה: המסמך דורש עיון מעמיק. מומלץ לתאם פגישה עם עורך הדין להסבר מפורט."


def _generate_next_steps(data: dict) -> list[str]:
    """Generate recommended next steps."""
    steps = []
    llm = data.get("llm_analysis") or {}
    decision = llm.get("decision", "")
    doc_type = data.get("detected_doc_type", "")

    # Decision-based steps
    positive_words = ["מתקבל", "התקבל", "לקבל", "מזכה", "נעתר"]
    negative_words = ["נדח", "נדחה", "מרשיע", "נדחית", "לדחות"]

    if any(w in decision for w in negative_words):
        steps.append("לבחון אפשרות הגשת ערעור (יש מועד מוגבל!)")
        steps.append("לתאם פגישה עם עורך הדין לדיון באפשרויות")

    if any(w in decision for w in positive_words):
        steps.append("לוודא ביצוע ההחלטה בזמן")
        steps.append("לשמור את המסמך – ייתכן שהצד השני יערער")

    # Document type specific
    if doc_type in ("כתב_תביעה",):
        steps.append("יש להגיש כתב הגנה בתוך 60 יום (תקנות סדר הדין האזרחי, 2018)")
        steps.append("לא להתעלם – חייבים להגיב!")

    if doc_type in ("חוזה", "הסכם"):
        steps.append("לקרוא את כל הסעיפים לפני חתימה")
        steps.append("לשים לב לתאריכי יעד ולסעיפי ביטול")
        steps.append("לשמור עותק חתום")

    if not steps:
        steps.append("לשמור את המסמך במקום בטוח")
        steps.append("לתאם פגישה עם עורך הדין לדיון")

    return steps


# ===================================================================
#  PUBLIC API
# ===================================================================

def generate_client_explanation(data: dict) -> ClientExplanation:
    """
    Generate a plain-language client explanation from an analysis record.

    Args:
        data: Full analysis dict (from _full_analysis.json)

    Returns:
        ClientExplanation with all sections in simple Hebrew.
    """
    return ClientExplanation(
        file_name=data.get("file_name", ""),
        what_is_this=_generate_what_is_this(data),
        what_happened=_generate_what_happened(data),
        what_decided=_generate_what_decided(data),
        what_it_means=_generate_what_it_means(data),
        bottom_line=_generate_bottom_line(data),
        next_steps=_generate_next_steps(data),
        technical_summary=data.get("llm_analysis", {}).get("summary_hebrew", ""),
    )


def generate_client_explanation_with_llm(data: dict, client_context: str = "") -> ClientExplanation:
    """
    Generate LLM-enhanced client explanation.

    Args:
        data: Full analysis dict
        client_context: Optional context about the client's role (תובע/נתבע/צד שלישי)

    Returns:
        ClientExplanation with LLM-enriched content.
    """
    # Rule-based first
    explanation = generate_client_explanation(data)

    from src.config import cfg
    if not cfg.has_any_llm:
        return explanation

    from src.llm_analyzer import call_llm

    system_prompt = """אתה עורך דין ישראלי שמסביר ללקוח (שאינו משפטן) מה קורה בתיק שלו.

כללים חשובים:
- כתוב בשפה פשוטה וברורה
- אל תשתמש במונחים משפטיים בלי להסביר אותם
- היה ישיר ותכליתי
- אל תפחיד, אבל גם אל תמעיט
- תן תמונה מאוזנת

החזר JSON בלבד:
{
  "what_is_this": "הסבר מה זה המסמך הזה (2-3 משפטים)",
  "what_happened": "מה קרה – סיפור קצר ופשוט (3-5 משפטים)",
  "what_decided": "מה הוחלט (2-3 משפטים)",
  "what_it_means": "מה זה אומר בשבילך – השלכות מעשיות (3-5 משפטים)",
  "bottom_line": "שורה תחתונה – משפט אחד או שניים",
  "next_steps": ["צעד 1", "צעד 2", "צעד 3"],
  "risks": ["סיכון אפשרי 1", "סיכון 2"],
  "opportunities": ["הזדמנות 1", "הזדמנות 2"],
  "timeline_note": "הערה על לוחות זמנים חשובים",
  "cost_note": "הערה על עלויות צפויות (אם רלוונטי)"
}"""

    # Build summary for LLM
    llm = data.get("llm_analysis") or {}
    meta = llm.get("metadata", {})

    user_prompt = f"""הסבר ללקוח את המסמך הבא:

שם הקובץ: {data.get('file_name', '')}
סוג מסמך: {data.get('detected_doc_type', '')}
{f'תפקיד הלקוח: {client_context}' if client_context else ''}

תקציר טכני: {llm.get('summary_hebrew', 'לא זמין')}
החלטה: {llm.get('decision', 'לא זמין')}
הנמקה: {llm.get('court_reasoning', 'לא זמין')}
צדדים: {meta.get('plaintiff', '?')} נגד {meta.get('defendant', '?')}
ערכאה: {meta.get('court_type', '?')}
נושא: {meta.get('subject', '?')}
"""

    try:
        raw, provider, model = call_llm(system_prompt, user_prompt)
        from src.llm_analyzer import strip_llm_json
        clean = strip_llm_json(raw)

        llm_data = json.loads(clean)

        explanation.what_is_this = llm_data.get("what_is_this", explanation.what_is_this)
        explanation.what_happened = llm_data.get("what_happened", explanation.what_happened)
        explanation.what_decided = llm_data.get("what_decided", explanation.what_decided)
        explanation.what_it_means = llm_data.get("what_it_means", explanation.what_it_means)
        explanation.bottom_line = llm_data.get("bottom_line", explanation.bottom_line)
        explanation.next_steps = llm_data.get("next_steps", explanation.next_steps)
        explanation.risks = llm_data.get("risks", [])
        explanation.opportunities = llm_data.get("opportunities", [])
        explanation.timeline_summary = llm_data.get("timeline_note", "")
        explanation.cost_implications = llm_data.get("cost_note", "")
        explanation.provider = provider
        explanation.model = model
        explanation.confidence = 0.85

        logger.info("Client explanation generated via %s", provider)

    except Exception as e:
        logger.warning("LLM client explanation failed: %s – using rule-based", e)

    return explanation


def explanation_to_markdown(exp: ClientExplanation) -> str:
    """Convert a client explanation to a readable Markdown document."""
    lines = [
        f"# הסבר ללקוח – {exp.file_name}",
        "",
        "---",
        "",
        "## 📄 מה זה המסמך הזה?",
        "",
        exp.what_is_this,
        "",
        "## 📖 מה קרה?",
        "",
        exp.what_happened,
        "",
        "## ⚖️ מה הוחלט?",
        "",
        exp.what_decided,
        "",
        "## 💡 מה זה אומר בשבילך?",
        "",
        exp.what_it_means,
        "",
        "## 🎯 שורה תחתונה",
        "",
        f"**{exp.bottom_line}**",
        "",
    ]

    if exp.next_steps:
        lines.extend(["## ✅ מה עושים עכשיו?", ""])
        for i, step in enumerate(exp.next_steps, 1):
            lines.append(f"{i}. {step}")
        lines.append("")

    if exp.risks:
        lines.extend(["## ⚠️ סיכונים שצריך לדעת עליהם", ""])
        for risk in exp.risks:
            lines.append(f"- {risk}")
        lines.append("")

    if exp.opportunities:
        lines.extend(["## 🌟 הזדמנויות", ""])
        for opp in exp.opportunities:
            lines.append(f"- {opp}")
        lines.append("")

    if exp.timeline_summary:
        lines.extend(["## ⏰ לוחות זמנים", "", exp.timeline_summary, ""])

    if exp.cost_implications:
        lines.extend(["## 💰 עלויות", "", exp.cost_implications, ""])

    lines.extend([
        "---",
        "",
        "*מסמך זה הופק אוטומטית ומיועד להסבר ראשוני בלבד. יש להתייעץ עם עורך הדין לפרטים מלאים.*",
    ])

    return "\n".join(lines)


def explanation_to_dict(exp: ClientExplanation) -> dict:
    """Convert ClientExplanation to a serializable dict."""
    return {
        "file_name": exp.file_name,
        "what_is_this": exp.what_is_this,
        "what_happened": exp.what_happened,
        "what_decided": exp.what_decided,
        "what_it_means": exp.what_it_means,
        "bottom_line": exp.bottom_line,
        "next_steps": exp.next_steps,
        "risks": exp.risks,
        "opportunities": exp.opportunities,
        "timeline_summary": exp.timeline_summary,
        "cost_implications": exp.cost_implications,
        "technical_summary": exp.technical_summary,
        "confidence": exp.confidence,
        "provider": exp.provider,
    }
