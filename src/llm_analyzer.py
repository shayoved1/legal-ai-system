"""
LLM-powered Legal Document Analyzer.

Connects to OpenAI (GPT-4o) or Anthropic (Claude) to perform:
  - Document classification (type, court, subject)
  - Metadata extraction (judge, parties, case number, date)
  - Summarization (Hebrew + English)
  - Legal reasoning extraction
  - Key arguments & precedents identification
"""
from __future__ import annotations

import json
import logging
from typing import Optional

from src.config import cfg
from src.models import (
    LLMAnalysis,
    DocumentMetadata,
    DocumentType,
    CourtType,
    LegalEntity,
)

logger = logging.getLogger("LegalAgent.LLM")

# ---------------------------------------------------------------------------
# Lazy-load LLM clients
# ---------------------------------------------------------------------------
_openai_client = None
_anthropic_client = None


def _get_openai():
    global _openai_client
    if _openai_client is None:
        from openai import OpenAI
        _openai_client = OpenAI(api_key=cfg.OPENAI_API_KEY)
    return _openai_client


def _get_anthropic():
    global _anthropic_client
    if _anthropic_client is None:
        import anthropic
        _anthropic_client = anthropic.Anthropic(api_key=cfg.ANTHROPIC_API_KEY)
    return _anthropic_client


# ===================================================================
#  SYSTEM PROMPTS
# ===================================================================

ANALYSIS_SYSTEM_PROMPT = """אתה מומחה בכיר לניתוח מסמכים משפטיים ישראליים עם ניסיון של 20 שנה במשפט הישראלי. אתה מנתח מסמכים בעברית ובאנגלית ומחזיר ניתוח מובנה מדויק ומעמיק.

⚠️ חשוב: הטקסט עשוי להכיל שגיאות OCR, אותיות מעורבלות, או ארטיפקטים של עיבוד טקסט עברי (RTL). נסה לפענח את הכוונה המקורית גם אם יש שיבושים קלים.

עליך להחזיר JSON (**ורק JSON**, בלי markdown fences, בלי הסברים**) עם המבנה הבא:

{
  "summary_hebrew": "תקציר מקיף של המסמך בעברית (5-10 משפטים). כלול: מהות ההליך, הצדדים, הטענות העיקריות, ההחלטה והנימוקים המרכזיים. אם יש סכומים כספיים – ציין אותם.",
  "summary_english": "Comprehensive document summary in English (5-10 sentences). Include: nature of proceedings, parties, main arguments, decision and key reasoning. Mention monetary amounts if present.",
  "document_type": "אחד מ: פסק_דין | החלטה | כתב_תביעה | כתב_הגנה | חוזה | הסכם | חוות_דעת | ערעור | בקשה | תקנה | חוק | סיכומים | פרוטוקול | תצהיר | אחר",
  "court_type": "אחד מ: עליון | מחוזי | שלום | עבודה | משפחה | צבאי | מנהלי | רבני | דתי | לא_מזוהה",
  "case_number": "מספר תיק מלא כפי שמופיע במסמך (לדוגמה: ת\"א 12345-01-20)",
  "date": "תאריך המסמך בפורמט YYYY-MM-DD. אם לא ברור – השאר ריק.",
  "judge": "שם מלא של השופט/ת הראשי/ת (ללא תואר כב')",
  "judges": ["שם מלא של כל שופט/דיין בהרכב"],
  "plaintiff": "שם מלא של התובע / המבקש / המערער",
  "defendant": "שם מלא של הנתבע / המשיב",
  "parties": [
    {"entity_type": "party", "value": "שם מלא", "role": "תובע/מבקש/מערער"},
    {"entity_type": "party", "value": "שם מלא", "role": "נתבע/משיב"},
    {"entity_type": "attorney", "value": "שם עו\"ד", "role": "ב\"כ התובע"},
    {"entity_type": "attorney", "value": "שם עו\"ד", "role": "ב\"כ הנתבע"}
  ],
  "subject": "נושא המסמך (2-3 משפטים): תחום משפטי, עילת התביעה, הסעד המבוקש, סכומים כספיים",
  "result": "התוצאה הסופית (1-2 משפטים): התקבלה/נדחתה, סכומים שנפסקו, צווים, הוצאות, שכ\"ט",
  "key_arguments": [
    "טענת התובע/המבקש: פירוט מדויק של הטענה העיקרית",
    "טענת הנתבע/המשיב: פירוט מדויק של הטענה העיקרית",
    "טענה נוספת: פירוט (אם רלוונטי)"
  ],
  "court_reasoning": "הנמקת בית המשפט (פסקה מפורטת): איזה דין יושם, איך פורשו העובדות, מדוע התקבלה/נדחתה כל טענה, הבחנות מתקדימים",
  "decision": "ההחלטה הסופית המלאה: פסיקה, סכומים, הוצאות, מועדים, צווים",
  "legal_principles": [
    "עיקרון משפטי שנקבע או יושם + הסבר קצר",
    "עיקרון נוסף (אם רלוונטי)"
  ],
  "precedents_cited": [
    "ע\"א 1234/56 פלוני נ' אלמוני – העיקרון שנקבע",
    "חוק/תקנה שצוטט – סעיף ספציפי"
  ],
  "confidence": 0.85
}

═══ הנחיות לפי סוג מסמך ═══

פסק דין / החלטה:
- חובה למלא: court_reasoning, decision, legal_principles, precedents_cited
- ציין סכומים כספיים מדויקים (אם נפסקו)
- ציין הוצאות משפט ושכר טרחה
- פרט אילו טענות התקבלו ואילו נדחו

פרוטוקול דיון:
- ציין מי נכח (שופטים, עורכי דין, צדדים, עדים)
- ב-key_arguments: ציין מה כל צד טען, עם ציון מי אמר
- ב-parties: כלול את כל עורכי הדין שהופיעו
- ב-result: ציין החלטות ביניים, מועד דיון הבא

כתב תביעה / בקשה:
- ב-subject: ציין עילת התביעה המדויקת
- ב-key_arguments: פרט את הטענות כפי שנטענו
- ב-result: ציין הסעד/ים המבוקש/ים

חוות דעת:
- ב-parties: ציין שם המומחה ותחום מומחיותו
- ב-key_arguments: ציין ממצאים מרכזיים
- ב-court_reasoning: ניתוח ומסקנות המומחה

תצהיר:
- ב-parties: ציין שם המצהיר/ה ותפקידו/ה
- ב-key_arguments: העובדות העיקריות שנטענו בתצהיר

חוזה / הסכם:
- ב-parties: כל הצדדים לחוזה
- ב-subject: מהות ההסכם
- ב-key_arguments: תנאים והתחייבויות עיקריות
- ב-result: תמורה, מועדים, תנאי ביטול

═══ כללי confidence (בין 0.0 ל-1.0) ═══
- 0.90-1.0: מסמך ברור לחלוטין, כל השדות מזוהים בוודאות גבוהה
- 0.75-0.89: רוב השדות ברורים, אי-ודאות קלה בחלקם
- 0.55-0.74: חלק מהשדות לא ברורים, הטקסט חלקי או פגום
- 0.35-0.54: הטקסט מעורפל, ניחושים רבים
- 0.0-0.34: הטקסט כמעט בלתי קריא

כללים:
- אם שדה לא רלוונטי לסוג המסמך (למשל court_reasoning בחוזה) – החזר ערך ריק ("" או [])
- שמות: תמיד שם מלא (פרטי + משפחה). אם רק שם אחד מופיע – ציין מה שזמין
- הכל בעברית למעט summary_english
- חזור ONLY JSON, ללא markdown fences, ללא טקסט נוסף"""

QUERY_SYSTEM_PROMPT = """אתה עוזר משפטי חכם. אתה מקבל שאלה ומספר קטעים ממסמכים משפטיים רלוונטיים.

עליך:
1. לענות על השאלה בהתבסס על המסמכים שסופקו
2. לציין מאילו מסמכים שאבת את המידע
3. אם אין מספיק מידע, ציין זאת בכנות
4. ענה בעברית
5. היה מדויק ומקצועי

אל תמציא מידע שלא קיים במסמכים."""


# ===================================================================
#  TOKEN USAGE TRACKING
# ===================================================================

_usage_log: list[dict] = []  # Module-level accumulator

# Approximate pricing per 1M tokens (USD) as of 2026
_PRICING = {
    "gpt-4o":              {"input": 2.50, "output": 10.00},
    "gpt-4o-mini":         {"input": 0.15, "output": 0.60},
    "gpt-4-turbo":         {"input": 10.00, "output": 30.00},
    "text-embedding-3-small": {"input": 0.02, "output": 0.0},
    "claude-sonnet-4-20250514":    {"input": 3.00, "output": 15.00},
    "claude-3-5-sonnet-20241022": {"input": 3.00, "output": 15.00},
    "claude-3-haiku-20240307":    {"input": 0.25, "output": 1.25},
    "claude-3-opus-20240229":     {"input": 15.00, "output": 75.00},
}


def _record_usage(provider: str, model: str, prompt_tokens: int, completion_tokens: int):
    """Record token usage for cost tracking."""
    pricing = _PRICING.get(model, {"input": 5.0, "output": 15.0})
    cost = (prompt_tokens * pricing["input"] + completion_tokens * pricing["output"]) / 1_000_000
    _usage_log.append({
        "provider": provider,
        "model": model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "cost_usd": round(cost, 6),
        "timestamp": __import__("datetime").datetime.now().isoformat(),
    })


def get_token_usage() -> dict:
    """Get aggregated token usage stats."""
    if not _usage_log:
        return {"total_calls": 0, "total_tokens": 0, "total_cost_usd": 0.0, "calls": []}
    return {
        "total_calls": len(_usage_log),
        "total_tokens": sum(u["total_tokens"] for u in _usage_log),
        "total_prompt_tokens": sum(u["prompt_tokens"] for u in _usage_log),
        "total_completion_tokens": sum(u["completion_tokens"] for u in _usage_log),
        "total_cost_usd": round(sum(u["cost_usd"] for u in _usage_log), 4),
        "calls": _usage_log[-20:],  # Last 20 calls
    }


def reset_token_usage():
    """Reset usage counters."""
    _usage_log.clear()


# ===================================================================
#  CORE LLM CALLS
# ===================================================================

def _call_openai(system: str, user: str, model: str | None = None) -> str:
    """Call OpenAI chat completion and return the response text."""
    client = _get_openai()
    model = model or cfg.OPENAI_MODEL
    logger.info("Calling OpenAI %s ...", model)
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.1,
        max_tokens=4096,
    )
    # Track usage
    if response.usage:
        _record_usage("openai", model, response.usage.prompt_tokens, response.usage.completion_tokens)
    return response.choices[0].message.content.strip()


def _call_anthropic(system: str, user: str, model: str | None = None) -> str:
    """Call Anthropic messages API and return the response text."""
    client = _get_anthropic()
    model = model or cfg.ANTHROPIC_MODEL
    logger.info("Calling Anthropic %s ...", model)
    response = client.messages.create(
        model=model,
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": user}],
        temperature=0.1,
    )
    # Track usage
    if hasattr(response, 'usage') and response.usage:
        _record_usage("anthropic", model, response.usage.input_tokens, response.usage.output_tokens)
    return response.content[0].text.strip()


def call_llm(system: str, user: str) -> tuple[str, str, str]:
    """
    Call the active LLM provider.

    Returns:
        (response_text, provider_name, model_name)
    """
    provider = cfg.get_active_provider()
    if provider == "openai":
        text = _call_openai(system, user)
        return text, "openai", cfg.OPENAI_MODEL
    elif provider == "anthropic":
        text = _call_anthropic(system, user)
        return text, "anthropic", cfg.ANTHROPIC_MODEL
    else:
        raise RuntimeError(
            "No LLM API key configured. Set OPENAI_API_KEY or ANTHROPIC_API_KEY in your .env file."
        )


# ===================================================================
#  JSON UTILITIES (shared across modules)
# ===================================================================

def strip_llm_json(raw: str) -> str:
    """Strip markdown code fences from LLM JSON responses.

    Use this instead of duplicating fence-stripping logic.
    Returns the cleaned string (still needs json.loads).
    """
    text = raw.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines)
    return text


# ===================================================================
#  DOCUMENT ANALYSIS
# ===================================================================

def _parse_analysis_json(raw: str) -> dict:
    """Parse JSON from LLM response, handling markdown fences."""
    return json.loads(strip_llm_json(raw))


def _safe_enum(enum_cls, value, default):
    """Safely convert a string to an enum value."""
    if not value:
        return default
    try:
        return enum_cls(value)
    except ValueError:
        return default


def analyze_document(text: str, file_name: str = "") -> LLMAnalysis:
    """
    Send document text to LLM for full legal analysis.

    Args:
        text: Extracted document text
        file_name: Original filename (for context)

    Returns:
        LLMAnalysis with all extracted information
    """
    if not cfg.has_any_llm:
        logger.warning("No LLM configured – returning empty analysis")
        return LLMAnalysis()

    # Truncate if too long
    truncated = text[:cfg.MAX_TEXT_FOR_LLM]
    if len(text) > cfg.MAX_TEXT_FOR_LLM:
        truncated += f"\n\n[... המסמך קוצר. אורך מקורי: {len(text)} תווים]"

    user_prompt = f"שם הקובץ: {file_name}\n\nתוכן המסמך:\n{truncated}"

    try:
        raw_response, provider, model = call_llm(ANALYSIS_SYSTEM_PROMPT, user_prompt)
        data = _parse_analysis_json(raw_response)

        # Build metadata
        parties = []
        for p in data.get("parties", []):
            if isinstance(p, dict):
                parties.append(LegalEntity(
                    entity_type=p.get("entity_type", "party"),
                    value=p.get("value", ""),
                    role=p.get("role"),
                ))

        metadata = DocumentMetadata(
            document_type=_safe_enum(DocumentType, data.get("document_type"), DocumentType.UNKNOWN),
            court_type=_safe_enum(CourtType, data.get("court_type"), CourtType.UNKNOWN),
            case_number=data.get("case_number"),
            date=data.get("date"),
            judge=data.get("judge"),
            judges=data.get("judges", []),
            plaintiff=data.get("plaintiff"),
            defendant=data.get("defendant"),
            parties=parties,
            subject=data.get("subject"),
            result=data.get("result"),
        )

        analysis = LLMAnalysis(
            summary_hebrew=data.get("summary_hebrew", ""),
            summary_english=data.get("summary_english", ""),
            key_arguments=data.get("key_arguments", []),
            court_reasoning=data.get("court_reasoning", ""),
            decision=data.get("decision", ""),
            legal_principles=data.get("legal_principles", []),
            precedents_cited=data.get("precedents_cited", []),
            metadata=metadata,
            confidence=float(data.get("confidence", 0.0)),
            provider=provider,
            model=model,
        )

        logger.info(
            "  ✓ LLM analysis complete – type=%s, confidence=%.0f%%",
            metadata.document_type.value,
            analysis.confidence * 100,
        )
        return analysis

    except json.JSONDecodeError as e:
        logger.error("Failed to parse LLM JSON response: %s", e)
        return LLMAnalysis()
    except Exception as e:
        logger.error("LLM analysis failed: %s", e)
        return LLMAnalysis()


# ===================================================================
#  QUESTION ANSWERING
# ===================================================================

def answer_question(question: str, context_chunks: list[dict]) -> tuple[str, str, str]:
    """
    Answer a legal question using retrieved document chunks.

    Args:
        question: The user's question in Hebrew or English
        context_chunks: List of dicts with 'text', 'source', 'score' keys

    Returns:
        (answer_text, provider, model)
    """
    if not context_chunks:
        return "לא נמצאו מסמכים רלוונטיים לשאלה.", "", ""

    # Build context
    context_parts = []
    for i, chunk in enumerate(context_chunks, 1):
        source = chunk.get("source", "unknown")
        text = chunk.get("text", "")
        context_parts.append(f"--- מסמך {i} ({source}) ---\n{text}")

    context_text = "\n\n".join(context_parts)
    user_prompt = f"שאלה: {question}\n\nמסמכים רלוונטיים:\n{context_text}"

    answer, provider, model = call_llm(QUERY_SYSTEM_PROMPT, user_prompt)
    return answer, provider, model
