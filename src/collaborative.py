"""
Collaborative Legal Reasoning – חשיבה משפטית משותפת.

Interactive reasoning module for working WITH the lawyer:
  - Multi-turn analysis sessions
  - Hypothesis testing ("what if" scenarios)
  - Legal strategy exploration
  - Devil's advocate mode
  - Structured legal analysis (IRAC/CREAC)
  - Argument strengthening suggestions
  - Case theory development
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

logger = logging.getLogger("LegalAgent.Collaborative")


# ===================================================================
#  DATA STRUCTURES
# ===================================================================

@dataclass
class ReasoningTurn:
    """A single turn in a collaborative reasoning session."""
    role: str  # "user" | "agent" | "system"
    content: str
    turn_type: str = ""  # "hypothesis" | "analysis" | "counter" | "summary" | "question" | "answer"
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class Hypothesis:
    """A legal hypothesis to test."""
    statement: str
    supporting_evidence: list[str] = field(default_factory=list)
    contradicting_evidence: list[str] = field(default_factory=list)
    assessment: str = ""  # "supported" | "refuted" | "inconclusive"
    confidence: float = 0.0
    reasoning: str = ""


@dataclass
class IracAnalysis:
    """IRAC structured analysis (Issue, Rule, Application, Conclusion)."""
    issue: str = ""        # What's the legal question?
    rule: str = ""         # What's the applicable law?
    application: str = ""  # How does the law apply to these facts?
    conclusion: str = ""   # What's the result?


@dataclass
class CollaborativeSession:
    """A collaborative reasoning session."""
    session_id: str = ""
    file_name: str = ""
    started_at: str = field(default_factory=lambda: datetime.now().isoformat())

    # Conversation
    turns: list[ReasoningTurn] = field(default_factory=list)

    # Analysis artifacts
    hypotheses: list[Hypothesis] = field(default_factory=list)
    irac_analyses: list[IracAnalysis] = field(default_factory=list)

    # Session summary
    key_insights: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    action_items: list[str] = field(default_factory=list)

    # Provider info
    provider: str = ""
    model: str = ""


# ===================================================================
#  REASONING MODES
# ===================================================================

MODE_PROMPTS = {
    "analyze": """אתה שותף לחשיבה משפטית. עזור לנתח את הסוגיה בצורה מעמיקה ומאוזנת.
כללים:
- נתח את כל הצדדים
- הצבע על חוזקות וחולשות
- הפנה לעקרונות משפטיים רלוונטיים
- ענה בעברית""",

    "devils_advocate": """אתה "פרקליט השטן" – תפקידך לתקוף את הטענות ולהציג את הצד השני.
כללים:
- מצא את החולשות בכל טענה
- הצג טענות נגד חזקות
- אל תוותר – תמיד מצא בעיה
- זה לטובת הלקוח – כדי להתכונן מראש
- ענה בעברית""",

    "strengthen": """אתה מומחה לחיזוק טענות משפטיות. עזור לחזק את הטענות ולמצוא תמיכה נוספת.
כללים:
- הצע ראיות נוספות שיכולות לתמוך
- הפנה לתקדימים רלוונטיים
- הצע ניסוחים משפטיים חזקים יותר
- ענה בעברית""",

    "what_if": """אתה מנתח תרחישים משפטיים. בדוק "מה אם" – כיצד שינוי בעובדות או בטענות ישפיע על התוצאה.
כללים:
- בדוק כל תרחיש בנפרד
- הערך את ההסתברות לכל תוצאה
- הצבע על נקודות מפנה קריטיות
- ענה בעברית""",

    "irac": """אתה מנתח משפטי שמשתמש בשיטת IRAC (Issue, Rule, Application, Conclusion).
נתח את הסוגיה המשפטית לפי המבנה:
1. Issue (שאלה) – מה השאלה המשפטית?
2. Rule (כלל) – מה הדין החל?
3. Application (יישום) – כיצד הדין חל על העובדות?
4. Conclusion (מסקנה) – מה התוצאה?

החזר JSON:
{
  "issue": "השאלה המשפטית",
  "rule": "הכלל המשפטי החל",
  "application": "יישום הכלל על העובדות",
  "conclusion": "המסקנה",
  "confidence": 0.8
}""",

    "strategy": """אתה יועץ אסטרטגי משפטי. עזור לבנות אסטרטגיה משפטית.
כללים:
- הצע מספר אפשרויות
- נתח יתרונות וחסרונות לכל אפשרות
- המלץ על האסטרטגיה המועדפת
- התחשב בעלויות, זמנים, וסיכויי הצלחה
- ענה בעברית""",
}


# ===================================================================
#  CORE ENGINE
# ===================================================================

def start_session(file_name: str = "", context: str = "") -> CollaborativeSession:
    """
    Start a new collaborative reasoning session.

    Args:
        file_name: Optional document name for context
        context: Optional initial context (document summary, etc.)

    Returns:
        New CollaborativeSession.
    """
    import hashlib
    session_id = hashlib.md5(f"{file_name}{datetime.now().isoformat()}".encode()).hexdigest()[:10]

    session = CollaborativeSession(
        session_id=session_id,
        file_name=file_name,
    )

    if context:
        session.turns.append(ReasoningTurn(
            role="system",
            content=f"הקשר מסמך: {context}",
            turn_type="system",
        ))

    logger.info("Started collaborative session %s for %s", session_id, file_name or "general")
    return session


def think_together(
    session: CollaborativeSession,
    user_input: str,
    mode: str = "analyze",
    document_context: str = "",
) -> str:
    """
    Process a thinking turn in the collaborative session.

    Args:
        session: The active session
        user_input: The user's question or input
        mode: One of 'analyze', 'devils_advocate', 'strengthen', 'what_if', 'irac', 'strategy'
        document_context: Additional document text for context

    Returns:
        The agent's response text.
    """
    from src.config import cfg

    # Record user turn
    session.turns.append(ReasoningTurn(
        role="user",
        content=user_input,
        turn_type="question",
    ))

    if not cfg.has_any_llm:
        # Fallback to rule-based
        response = _rule_based_response(user_input, mode, document_context)
    else:
        response = _llm_response(session, user_input, mode, document_context)

    # Record agent response
    session.turns.append(ReasoningTurn(
        role="agent",
        content=response,
        turn_type=mode,
    ))

    return response


def _rule_based_response(user_input: str, mode: str, context: str) -> str:
    """Generate a rule-based response when LLM is unavailable."""
    if mode == "devils_advocate":
        return (
            "🔴 מצב פרקליט השטן (בלי LLM):\n\n"
            "שאלות שכדאי לשאול:\n"
            "1. האם יש ראיות מספיקות לתמוך בטענה?\n"
            "2. מה הצד השני יטען בתגובה?\n"
            "3. האם יש תקדים שסותר את העמדה?\n"
            "4. האם נטל ההוכחה מתקיים?\n"
            "5. האם יש בעיות פרוצדורליות?\n\n"
            "💡 הפעל LLM (OpenAI/Anthropic) לניתוח מעמיק."
        )
    elif mode == "irac":
        return (
            "📐 ניתוח IRAC (בלי LLM):\n\n"
            "I – Issue (שאלה): מה השאלה המשפטית המרכזית?\n"
            "R – Rule (כלל): מה הדין החל? (חוק, תקנה, פסיקה)\n"
            "A – Application (יישום): כיצד הדין חל על העובדות?\n"
            "C – Conclusion (מסקנה): מה התוצאה?\n\n"
            "💡 הפעל LLM למילוי אוטומטי של הניתוח."
        )
    elif mode == "what_if":
        return (
            "🔮 ניתוח תרחישים (בלי LLM):\n\n"
            "כדי לבדוק תרחישי 'מה אם', שקול:\n"
            "1. מה אם הראיות היו חזקות/חלשות יותר?\n"
            "2. מה אם היה תקדים מחייב?\n"
            "3. מה אם הצד השני מסכים לפשרה?\n"
            "4. מה אם יש שינוי בחוק/פסיקה?\n\n"
            "💡 הפעל LLM לניתוח תרחישים מפורט."
        )
    else:
        return (
            "🤔 חשיבה משותפת (בלי LLM):\n\n"
            f"שאלה: {user_input}\n\n"
            "כדי לנתח את הסוגיה, שקול:\n"
            "- מה העובדות המרכזיות?\n"
            "- מה הדין החל?\n"
            "- מה התקדימים הרלוונטיים?\n"
            "- מה הטענות של כל צד?\n"
            "- מה הסיכויים?\n\n"
            "💡 הפעל LLM (OpenAI/Anthropic) לניתוח מעמיק ואינטראקטיבי."
        )


def _llm_response(
    session: CollaborativeSession,
    user_input: str,
    mode: str,
    document_context: str,
) -> str:
    """Generate an LLM-powered response."""
    from src.llm_analyzer import call_llm

    system = MODE_PROMPTS.get(mode, MODE_PROMPTS["analyze"])

    # Build conversation history for context
    history_parts = []
    for turn in session.turns[-10:]:  # Last 10 turns for context
        if turn.role == "system":
            history_parts.append(f"[הקשר] {turn.content}")
        elif turn.role == "user":
            history_parts.append(f"[משתמש] {turn.content}")
        elif turn.role == "agent":
            history_parts.append(f"[ניתוח] {turn.content[:500]}")

    history = "\n".join(history_parts) if history_parts else ""

    user_prompt_parts = []
    if document_context:
        user_prompt_parts.append(f"הקשר מסמך:\n{document_context[:3000]}")
    if history:
        user_prompt_parts.append(f"היסטוריית שיחה:\n{history}")
    user_prompt_parts.append(f"שאלה/בקשה:\n{user_input}")

    user_prompt = "\n\n".join(user_prompt_parts)

    try:
        response, provider, model = call_llm(system, user_prompt)
        session.provider = provider
        session.model = model

        # If IRAC mode, try to parse structured response
        if mode == "irac":
            try:
                from src.llm_analyzer import strip_llm_json
                clean = strip_llm_json(response)
                irac_data = json.loads(clean)
                irac = IracAnalysis(
                    issue=irac_data.get("issue", ""),
                    rule=irac_data.get("rule", ""),
                    application=irac_data.get("application", ""),
                    conclusion=irac_data.get("conclusion", ""),
                )
                session.irac_analyses.append(irac)

                # Format nicely
                response = (
                    f"📐 ניתוח IRAC:\n\n"
                    f"**I – שאלה (Issue):**\n{irac.issue}\n\n"
                    f"**R – כלל (Rule):**\n{irac.rule}\n\n"
                    f"**A – יישום (Application):**\n{irac.application}\n\n"
                    f"**C – מסקנה (Conclusion):**\n{irac.conclusion}"
                )
            except (json.JSONDecodeError, KeyError):
                pass  # Use raw response

        return response

    except Exception as e:
        logger.error("Collaborative LLM call failed: %s", e)
        return f"⚠️ שגיאה בעיבוד: {e}\n\nנסה שוב או השתמש במצב אחר."


def test_hypothesis(
    session: CollaborativeSession,
    hypothesis_text: str,
    document_context: str = "",
) -> Hypothesis:
    """
    Test a legal hypothesis against the available evidence.

    Args:
        session: Active session
        hypothesis_text: The hypothesis to test
        document_context: Document text for evidence

    Returns:
        Hypothesis with assessment.
    """
    from src.config import cfg

    hypothesis = Hypothesis(statement=hypothesis_text)

    if cfg.has_any_llm:
        from src.llm_analyzer import call_llm

        system = """אתה בודק השערות משפטיות. עליך לבדוק האם ההשערה נתמכת או נסתרת.

החזר JSON בלבד:
{
  "assessment": "supported / refuted / inconclusive",
  "confidence": 0.7,
  "supporting_evidence": ["ראיה תומכת 1"],
  "contradicting_evidence": ["ראיה סותרת 1"],
  "reasoning": "הסבר קצר לתוצאה"
}"""

        user = f"השערה: {hypothesis_text}\n\nהקשר:\n{document_context[:5000]}"

        try:
            raw, _, _ = call_llm(system, user)
            from src.llm_analyzer import strip_llm_json
            clean = strip_llm_json(raw)

            data = json.loads(clean)
            hypothesis.assessment = data.get("assessment", "inconclusive")
            hypothesis.confidence = float(data.get("confidence", 0.5))
            hypothesis.supporting_evidence = data.get("supporting_evidence", [])
            hypothesis.contradicting_evidence = data.get("contradicting_evidence", [])
            hypothesis.reasoning = data.get("reasoning", "")

        except Exception as e:
            logger.warning("Hypothesis testing failed: %s", e)
            hypothesis.assessment = "inconclusive"
            hypothesis.reasoning = f"ניתוח LLM נכשל: {e}"
    else:
        hypothesis.assessment = "inconclusive"
        hypothesis.reasoning = "נדרש LLM לבדיקת השערות. הגדר API key."

    session.hypotheses.append(hypothesis)

    # Record in conversation
    session.turns.append(ReasoningTurn(
        role="agent",
        content=f"בדיקת השערה: '{hypothesis_text}' → {hypothesis.assessment} (ביטחון: {hypothesis.confidence:.0%})\n{hypothesis.reasoning}",
        turn_type="hypothesis",
    ))

    return hypothesis


def summarize_session(session: CollaborativeSession) -> dict:
    """
    Generate a summary of the collaborative session.

    Returns dict with key insights, open questions, and action items.
    """
    from src.config import cfg

    summary = {
        "session_id": session.session_id,
        "file_name": session.file_name,
        "total_turns": len(session.turns),
        "hypotheses_tested": len(session.hypotheses),
        "irac_analyses": len(session.irac_analyses),
    }

    if cfg.has_any_llm and len(session.turns) > 2:
        from src.llm_analyzer import call_llm

        conversation = "\n".join(
            f"[{t.role}] {t.content[:300]}" for t in session.turns
        )

        system = """סכם את שיחת הניתוח המשפטי. החזר JSON:
{
  "key_insights": ["תובנה 1", "תובנה 2"],
  "open_questions": ["שאלה פתוחה 1"],
  "action_items": ["פעולה 1", "פעולה 2"],
  "session_summary": "סיכום השיחה ב-3-5 משפטים"
}"""

        try:
            raw, _, _ = call_llm(system, f"סכם שיחה:\n{conversation}")
            from src.llm_analyzer import strip_llm_json
            clean = strip_llm_json(raw)

            data = json.loads(clean)
            session.key_insights = data.get("key_insights", [])
            session.open_questions = data.get("open_questions", [])
            session.action_items = data.get("action_items", [])
            summary["key_insights"] = session.key_insights
            summary["open_questions"] = session.open_questions
            summary["action_items"] = session.action_items
            summary["session_summary"] = data.get("session_summary", "")

        except Exception as e:
            logger.warning("Session summary failed: %s", e)

    return summary


def session_to_dict(session: CollaborativeSession) -> dict:
    """Convert session to a serializable dict."""
    return {
        "session_id": session.session_id,
        "file_name": session.file_name,
        "started_at": session.started_at,
        "turns": [
            {
                "role": t.role,
                "content": t.content,
                "turn_type": t.turn_type,
                "timestamp": t.timestamp,
            }
            for t in session.turns
        ],
        "hypotheses": [
            {
                "statement": h.statement,
                "assessment": h.assessment,
                "confidence": h.confidence,
                "supporting_evidence": h.supporting_evidence,
                "contradicting_evidence": h.contradicting_evidence,
                "reasoning": h.reasoning,
            }
            for h in session.hypotheses
        ],
        "irac_analyses": [
            {
                "issue": a.issue,
                "rule": a.rule,
                "application": a.application,
                "conclusion": a.conclusion,
            }
            for a in session.irac_analyses
        ],
        "key_insights": session.key_insights,
        "open_questions": session.open_questions,
        "action_items": session.action_items,
        "provider": session.provider,
        "model": session.model,
    }
