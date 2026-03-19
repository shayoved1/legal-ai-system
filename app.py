"""
LegalAgent – Streamlit Web UI (v3).

Full-featured interface for Israeli legal document analysis:
  - System status & module overview
  - Upload and analyze PDFs (12-step pipeline)
  - Browse analyzed documents with full details
  - Citation browser
  - Document structure viewer
  - Timeline viewer
  - Ratio decidendi viewer
  - Document comparison
  - Cross-document synthesis
  - Legal Q&A (RAG)
  - Semantic search
  - Client explanation generator
  - Risk analysis
  - Collaborative reasoning
  - Report generation
"""
import streamlit as st
import json
import sys
import os
from pathlib import Path
from datetime import datetime

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import cfg
from src.agent import (
    ingest_pdf, ingest_all, ask, get_system_status, compare_documents,
    generate_report, synthesize, explain_for_client, analyze_document_risk,
    extract_document_ratio,
)

# ===================================================================
#  PAGE CONFIG
# ===================================================================

st.set_page_config(
    page_title="LegalAgent ⚖️",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ===================================================================
#  AUTHENTICATION
# ===================================================================

def _check_auth():
    """Simple password authentication."""
    if not cfg.APP_PASSWORD:
        return True  # No password configured, skip auth

    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False

    if st.session_state.authenticated:
        return True

    st.title("🔐 LegalAgent – כניסה")
    st.markdown("---")
    password = st.text_input("סיסמה:", type="password", key="login_pw")
    if st.button("🔓 כנס", type="primary"):
        if password == cfg.APP_PASSWORD:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("❌ סיסמה שגויה")
    return False


if not _check_auth():
    st.stop()

# ===================================================================
#  CACHED HELPERS  (avoid re-running heavy I/O on every page switch)
# ===================================================================

@st.cache_data(ttl=120, show_spinner=False)
def _cached_system_status():
    return get_system_status()

@st.cache_data(ttl=15, show_spinner=False)
def _cached_analysis_files() -> list[str]:
    """Return list of analysis file paths as strings (serialisable)."""
    return [str(p) for p in sorted(cfg.OUTPUT_DIR.glob("*_full_analysis.json"))]

# ===================================================================
#  SIDEBAR
# ===================================================================

st.sidebar.title("⚖️ LegalAgent")
st.sidebar.caption("מערכת ניתוח מסמכים משפטיים ישראליים")
st.sidebar.markdown("---")

page = st.sidebar.radio(
    "ניווט",
    [
        "🏠 סטטוס מערכת",
        "📤 טעינת מסמכים",
        "📚 מסמכים מנותחים",
        "📜 אזכורים משפטיים",
        "🏗️ מבנה מסמך",
        "📅 ציר זמן",
        "⚖️ רציו (Ratio)",
        "🔄 סינתזה חוצת-מסמכים",
        "⚖️ השוואת מסמכים",
        "❓ שאלות משפטיות",
        "🔍 חיפוש סמנטי",
        "👤 הסבר ללקוח",
        "📊 ניתוח סיכונים",
        "🧠 חשיבה משותפת",
        "📝 הפקת דוחות",
        "📆 מחשבון מועדים",
        "🕸️ רשת אזכורים",
        "💰 שימוש ועלויות",
    ],
)

st.sidebar.markdown("---")
status = _cached_system_status()
if status["config"]["openai_key_set"]:
    st.sidebar.success(f"✅ OpenAI: {status['config']['openai_model']}")
elif status["config"]["anthropic_key_set"]:
    st.sidebar.success(f"✅ Anthropic: {status['config']['anthropic_model']}")
else:
    st.sidebar.error("❌ אין LLM מוגדר – הגדר API key ב-.env")

st.sidebar.metric("📄 PDFs זמינים", status["pdfs_available"])
st.sidebar.metric("✅ ניתוחים", status["analyses_completed"])
st.sidebar.metric("🧠 מסמכים ב-Vector DB", status["vector_store"].get("total_documents", 0))

# Token usage in sidebar
from src.llm_analyzer import get_token_usage
_usage = get_token_usage()
if _usage["total_calls"] > 0:
    st.sidebar.markdown("---")
    st.sidebar.caption(f"💰 {_usage['total_calls']} קריאות LLM | ${_usage['total_cost_usd']:.4f}")

# Logout button
if cfg.APP_PASSWORD and st.sidebar.button("🚪 התנתק"):
    st.session_state.authenticated = False
    st.rerun()


# ===================================================================
#  HELPERS
# ===================================================================

# Map English rule-based types to Hebrew display names
_DOC_TYPE_HEBREW = {
    "ruling": "פסק דין",
    "contract": "חוזה/הסכם",
    "brief": "כתב טענות",
    "motion": "בקשה",
    "appeal": "ערעור",
    "opinion": "חוות דעת",
    "legislation": "חקיקה",
    "protocol": "פרוטוקול",
    "affidavit": "תצהיר",
    "unknown": "לא זוהה",
}


def _get_doc_type(data: dict) -> str:
    """Get best document type - prefer LLM type over rule-based."""
    llm = data.get("llm_analysis") or {}
    llm_type = (llm.get("metadata") or {}).get("document_type", "")
    rule_type = data.get("detected_doc_type", "unknown")

    # Prefer LLM type if it's meaningful
    if llm_type and llm_type not in ("לא_מזוהה", "אחר", "?"):
        return llm_type.replace("_", " ")

    # Fall back to translated rule-based type
    return _DOC_TYPE_HEBREW.get(rule_type, rule_type)


def _load_analysis_files() -> list[Path]:
    return [Path(p) for p in _cached_analysis_files()]


def _load_analysis(path: Path) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        return {"error": str(exc), "file_name": path.stem}


# ===================================================================
#  PAGES
# ===================================================================

# ----- System Status -----
if page == "🏠 סטטוס מערכת":
    st.title("🏠 סטטוס מערכת")
    st.markdown("---")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("📄 קבצי PDF", status["pdfs_available"])
    with col2:
        st.metric("✅ ניתוחים", status["analyses_completed"])
    with col3:
        st.metric("📝 דוחות", status["reports_generated"])
    with col4:
        vs = status["vector_store"]
        st.metric("🧠 Chunks ב-DB", vs.get("total_chunks", 0))

    st.subheader("מודולים פעילים")
    modules = status.get("modules", {})
    cols = st.columns(3)
    for i, (mod, active) in enumerate(modules.items()):
        with cols[i % 3]:
            icon = "✅" if active else "❌"
            st.write(f"{icon} {mod}")

    st.subheader(f"צינור עיבוד: {status.get('pipeline_steps', '?')} שלבים")
    st.markdown("""
    1. חילוץ טקסט מ-PDF (pdfplumber / pdfminer / OCR)
    2. נרמול טקסט עברי (קיצורים, ניקוד, RTL)
    3. הערכת איכות טקסט
    4. זיהוי מבנה מסמך (חלקים, סעיפים)
    5. חילוץ אזכורים (פסקי דין, חוקים, תקנות)
    6. סיווג תחום משפטי
    7. חילוץ ציר זמן (תאריכים, אירועים)
    8. ספירת מונחים משפטיים
    9. ניתוח LLM מעמיק
    10. חילוץ רציו (ratio decidendi)
    11. הטמעה ל-Vector Store
    12. שמירת רשומה מלאה
    """)

    with st.expander("קונפיגורציה מלאה"):
        st.json(status["config"])

    with st.expander("Vector Store"):
        st.json(status["vector_store"])


# ----- Upload & Ingest -----
elif page == "📤 טעינת מסמכים":
    st.title("📤 טעינת מסמכים")
    st.markdown("---")

    tab1, tab2 = st.tabs(["העלאת קובץ", "סריקת תיקייה"])

    with tab1:
        uploaded = st.file_uploader("בחר קובץ PDF", type=["pdf"], accept_multiple_files=True)
        skip_llm = st.checkbox("דלג על ניתוח LLM (חילוץ טקסט בלבד)", value=False)

        if uploaded and st.button("🚀 נתח", type="primary"):
            for file in uploaded:
                save_path = cfg.PDF_DIR / file.name
                with open(save_path, "wb") as f:
                    f.write(file.getvalue())

                with st.spinner(f"🔄 מנתח {file.name} (12 שלבים)..."):
                    record = ingest_pdf(save_path, skip_llm=skip_llm)

                if record:
                    st.success(
                        f"✅ {file.name} – {record.char_count:,} תווים | "
                        f"{len(record.citations)} אזכורים | "
                        f"{len(record.timeline_events)} אירועים | "
                        f"תחום: {record.primary_legal_area}"
                    )
                    if record.llm_analysis and record.llm_analysis.summary_hebrew:
                        st.info(f"📝 {record.llm_analysis.summary_hebrew}")
                else:
                    st.error(f"❌ נכשל: {file.name}")
            # Invalidate caches after ingestion
            _cached_analysis_files.clear()
            _cached_system_status.clear()

    with tab2:
        st.info(f"תיקיית PDF: `{cfg.PDF_DIR}`")
        pdf_count = len(list(cfg.PDF_DIR.glob("*.pdf")))
        st.write(f"נמצאו **{pdf_count}** קבצי PDF בתיקייה")

        skip_llm2 = st.checkbox("דלג על LLM", value=False, key="skip_llm_batch")
        if pdf_count > 0 and st.button("🚀 נתח הכל", type="primary"):
            with st.spinner(f"סורק {pdf_count} קבצים (מדלג על קבצים שכבר נותחו)..."):
                results = ingest_all(skip_llm=skip_llm2)
            _cached_analysis_files.clear()
            _cached_system_status.clear()
            if results:
                st.success(f"✅ הושלם: {len(results)} קבצים חדשים נותחו")
            else:
                st.info("✅ כל הקבצים כבר נותחו — אין מה לעבד.")


# ----- Browse Documents -----
elif page == "📚 מסמכים מנותחים":
    st.title("📚 מסמכים מנותחים")
    st.markdown("---")

    analysis_files = _load_analysis_files()

    if not analysis_files:
        st.info("אין עדיין מסמכים מנותחים. עבור לדף 'טעינת מסמכים' כדי להתחיל.")
    else:
        selected = st.selectbox(
            "בחר מסמך",
            analysis_files,
            format_func=lambda x: x.stem.replace("_full_analysis", ""),
        )

        if selected:
            data = _load_analysis(selected)

            # Header metrics
            c1, c2, c3, c4, c5 = st.columns(5)
            with c1:
                st.metric("תווים", f"{data.get('char_count', 0):,}")
            with c2:
                st.metric("מילים", f"{data.get('word_count', 0):,}")
            with c3:
                st.metric("אזכורים", data.get("citations_summary", {}).get("total", 0))
            with c4:
                st.metric("אירועים", len(data.get("timeline_events", [])))
            with c5:
                quality = data.get("text_quality", {})
                q_score = quality.get("quality_score", 0) if quality else 0
                st.metric("איכות", f"{q_score:.0%}")

            # Type & Area badges
            st.markdown(
                f"**סוג מסמך:** {_get_doc_type(data)} | "
                f"**תחום:** {data.get('primary_legal_area', '?')} | "
                f"**חילוץ:** {data.get('extraction_method', '?')}"
            )

            # LLM Analysis
            llm = data.get("llm_analysis")
            if llm:
                st.subheader("📋 ניתוח LLM")

                meta = llm.get("metadata", {})
                tc1, tc2, tc3, tc4 = st.columns(4)
                with tc1:
                    st.markdown(f"**סוג:** {meta.get('document_type', 'N/A')}")
                with tc2:
                    st.markdown(f"**ערכאה:** {meta.get('court_type', 'N/A')}")
                with tc3:
                    st.markdown(f"**תיק:** {meta.get('case_number', 'N/A')}")
                with tc4:
                    st.markdown(f"**תאריך:** {meta.get('date', 'N/A')}")

                if meta.get("judge"):
                    st.markdown(f"**שופט/ת:** {meta['judge']}")
                if meta.get("plaintiff") or meta.get("defendant"):
                    st.markdown(f"**צדדים:** {meta.get('plaintiff', '?')} נגד {meta.get('defendant', '?')}")

                if llm.get("summary_hebrew"):
                    st.markdown("#### תקציר")
                    st.write(llm["summary_hebrew"])

                if llm.get("decision"):
                    st.markdown("#### החלטה")
                    st.write(llm["decision"])

                if llm.get("key_arguments"):
                    st.markdown("#### טענות מרכזיות")
                    for arg in llm["key_arguments"]:
                        st.markdown(f"- {arg}")

                if llm.get("court_reasoning"):
                    st.markdown("#### הנמקה")
                    st.write(llm["court_reasoning"])

                if llm.get("legal_principles"):
                    st.markdown("#### עקרונות משפטיים")
                    for p in llm["legal_principles"]:
                        st.markdown(f"- {p}")

            # Legal Terms
            terms = data.get("legal_terms", [])
            if terms:
                with st.expander(f"📊 מונחים משפטיים ({len(terms)})"):
                    import pandas as pd
                    df = pd.DataFrame(terms)
                    st.dataframe(df, width='stretch', hide_index=True)

            # Legal Areas
            areas = data.get("legal_areas", [])
            if areas:
                with st.expander("📂 תחומים משפטיים"):
                    for a in areas:
                        st.markdown(f"- **{a.get('name', '?')}** (ציון: {a.get('score', 0)}, ביטחון: {a.get('confidence', 0):.0%})")

            # Text Preview
            with st.expander("📄 תצוגת טקסט"):
                st.text(data.get("text_preview", ""))

            # Delete / Re-analyze buttons
            st.markdown("---")
            dcol1, dcol2, dcol3 = st.columns([1, 1, 3])
            with dcol1:
                if st.button("🗑️ מחק ניתוח", type="secondary"):
                    # Also remove from vector store
                    file_name = selected.stem.replace("_full_analysis", "")
                    from src.vector_store import delete_document
                    delete_document(f"{file_name}.pdf")
                    selected.unlink()
                    _cached_analysis_files.clear()  # Invalidate cache
                    _cached_system_status.clear()
                    st.success("✅ הניתוח נמחק.")
                    st.rerun()
            with dcol2:
                file_name = selected.stem.replace("_full_analysis", "")
                pdf_path = cfg.PDF_DIR / f"{file_name}.pdf"
                if pdf_path.exists() and st.button("🔄 נתח מחדש"):
                    selected.unlink()  # Remove old analysis
                    with st.spinner(f"מנתח מחדש {file_name}..."):
                        record = ingest_pdf(pdf_path)
                    _cached_analysis_files.clear()
                    _cached_system_status.clear()
                    if record:
                        st.success("✅ ניתוח מחדש הושלם!")
                        st.rerun()
                    else:
                        st.error("❌ הניתוח מחדש נכשל")


# ----- Citation Browser -----
elif page == "📜 אזכורים משפטיים":
    st.title("📜 אזכורים משפטיים")
    st.markdown("---")

    analysis_files = _load_analysis_files()
    if not analysis_files:
        st.info("אין מסמכים מנותחים.")
    else:
        selected = st.selectbox(
            "בחר מסמך",
            analysis_files,
            format_func=lambda x: x.stem.replace("_full_analysis", ""),
            key="cite_select",
        )

        if selected:
            data = _load_analysis(selected)
            citations = data.get("citations", [])
            summary = data.get("citations_summary", {})

            # Summary metrics
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                st.metric("פסקי דין", summary.get("cases", 0))
            with c2:
                st.metric("חוקים", summary.get("statutes", 0))
            with c3:
                st.metric("תקנות", summary.get("regulations", 0))
            with c4:
                st.metric("סעיפים", summary.get("sections", 0))

            if citations:
                # Filter by type
                cite_types = sorted(set(c.get("citation_type", "?") for c in citations))
                selected_type = st.selectbox("סנן לפי סוג", ["הכל"] + cite_types)

                filtered = citations
                if selected_type != "הכל":
                    filtered = [c for c in citations if c.get("citation_type") == selected_type]

                st.write(f"**{len(filtered)} אזכורים:**")
                import urllib.parse
                for c in filtered:
                    label = c.get("raw", "?")
                    ctype = c.get("citation_type", "?")
                    details = []
                    if c.get("case_type"):
                        details.append(f"סוג: {c['case_type']}")
                    if c.get("number"):
                        details.append(f"מספר: {c['number']}")
                    if c.get("year"):
                        details.append(f"שנה: {c['year']}")
                    if c.get("statute_name"):
                        details.append(f"חוק: {c['statute_name']}")

                    # Build Nevo link
                    if ctype == "case" and c.get("case_type") and c.get("number"):
                        nevo_q = f"{c['case_type']} {c['number']}"
                        nevo_url = f"https://www.nevo.co.il/psika_word/{urllib.parse.quote(nevo_q)}"
                    elif ctype == "statute" and c.get("statute_name"):
                        nevo_url = f"https://www.nevo.co.il/law_word/{urllib.parse.quote(c['statute_name'])}"
                    else:
                        nevo_url = f"https://www.nevo.co.il/search?q={urllib.parse.quote(label)}"

                    detail_str = " | ".join(details) if details else ""
                    st.markdown(f"- **[{ctype}]** {label}  [🔗 נבו]({nevo_url})")
                    if detail_str:
                        st.caption(f"   {detail_str}")
            else:
                st.info("לא נמצאו אזכורים במסמך זה.")


# ----- Document Structure -----
elif page == "🏗️ מבנה מסמך":
    st.title("🏗️ מבנה מסמך")
    st.markdown("---")

    analysis_files = _load_analysis_files()
    if not analysis_files:
        st.info("אין מסמכים מנותחים.")
    else:
        selected = st.selectbox(
            "בחר מסמך",
            analysis_files,
            format_func=lambda x: x.stem.replace("_full_analysis", ""),
            key="struct_select",
        )

        if selected:
            data = _load_analysis(selected)
            doc_type = _get_doc_type(data)
            sections = data.get("sections", [])

            st.markdown(f"**סוג מסמך:** {doc_type}")
            st.markdown(f"**מספר חלקים:** {len(sections)}")
            st.markdown("---")

            if sections:
                for i, sec in enumerate(sections, 1):
                    title = sec.get("title", sec.get("section_type", f"חלק {i}"))
                    content = sec.get("content", "")
                    level = sec.get("level", 1)
                    prefix = "│  " * (level - 1) + "├─"

                    with st.expander(f"{prefix} {title} ({len(content)} תווים)"):
                        st.text(content[:800] if content else "(ריק)")
            else:
                st.info("לא זוהה מבנה ספציפי למסמך זה.")


# ----- Timeline -----
elif page == "📅 ציר זמן":
    st.title("📅 ציר זמן")
    st.markdown("---")

    analysis_files = _load_analysis_files()
    if not analysis_files:
        st.info("אין מסמכים מנותחים.")
    else:
        selected = st.selectbox(
            "בחר מסמך",
            analysis_files,
            format_func=lambda x: x.stem.replace("_full_analysis", ""),
            key="timeline_select",
        )

        if selected:
            data = _load_analysis(selected)
            events = data.get("timeline_events", [])

            if events:
                st.write(f"**{len(events)} אירועים זוהו**")

                # Filter by category
                categories = sorted(set(e.get("category", "?") for e in events))
                sel_cat = st.selectbox("סנן לפי קטגוריה", ["הכל"] + categories)

                filtered = events
                if sel_cat != "הכל":
                    filtered = [e for e in events if e.get("category") == sel_cat]

                for e in filtered:
                    date_str = e.get("date_text", "?")
                    event_date = e.get("event_date", "")
                    category = e.get("category", "?")
                    desc = e.get("description", "")
                    conf = e.get("confidence", 0)

                    col_date, col_desc = st.columns([1, 4])
                    with col_date:
                        st.markdown(f"**{date_str}**")
                        if event_date:
                            st.caption(str(event_date))
                    with col_desc:
                        st.markdown(f"[{category}] {desc[:200]}")
                    st.markdown("---")
            else:
                st.info("לא נמצאו אירועים עם תאריכים במסמך זה.")


# ----- Ratio Decidendi -----
elif page == "⚖️ רציו (Ratio)":
    st.title("⚖️ חילוץ רציו (Ratio Decidendi)")
    st.markdown("---")
    st.markdown("חילוץ העיקרון המשפטי המחייב, אמרות אגב, החלטות ודעות מיעוט.")

    analysis_files = _load_analysis_files()
    if not analysis_files:
        st.info("אין מסמכים מנותחים.")
    else:
        selected = st.selectbox(
            "בחר מסמך",
            analysis_files,
            format_func=lambda x: x.stem.replace("_full_analysis", ""),
            key="ratio_select",
        )

        use_llm = st.checkbox("השתמש ב-LLM לחילוץ מעמיק", value=True, key="ratio_llm")

        if selected and st.button("⚖️ חלץ רציו", type="primary"):
            file_name = selected.stem.replace("_full_analysis", "")
            with st.spinner("מנתח רציו..."):
                result = extract_document_ratio(file_name, use_llm=use_llm)

            if "error" in result:
                st.error(result["error"])
            else:
                st.success(f"ניתוח רציו הושלם (ביטחון: {result.get('confidence', 0):.0%})")

                bp = result.get("binding_principle", "")
                if bp:
                    st.markdown("### 📌 עיקרון מחייב")
                    st.info(bp)

                ratio = result.get("ratio_decidendi", "")
                if ratio:
                    with st.expander("📜 הרציו המלא"):
                        st.write(ratio[:2000])

                holdings = result.get("holdings", [])
                if holdings:
                    st.markdown("### 🏛️ החלטות אופרטיביות")
                    for h in holdings:
                        st.markdown(f"- {h[:200]}")

                obiter = result.get("obiter_dicta", [])
                if obiter:
                    with st.expander(f"💬 אמרות אגב ({len(obiter)})"):
                        for o in obiter:
                            st.markdown(f"- {o[:200]}")

                dissent = result.get("dissenting_opinions", [])
                if dissent:
                    with st.expander(f"🔴 דעות מיעוט ({len(dissent)})"):
                        for d in dissent:
                            st.markdown(f"- {d[:200]}")

                chain = result.get("reasoning_chain", [])
                if chain:
                    with st.expander(f"🔗 שרשרת הנמקה ({len(chain)} שלבים)"):
                        for i, step in enumerate(chain, 1):
                            st.markdown(f"{i}. {step[:200]}")

                rt = result.get("reasoning_type", "")
                if rt:
                    st.markdown(f"**שיטת הנמקה:** {rt}")

                followed = result.get("followed_precedents", [])
                distinguished = result.get("distinguished_precedents", [])
                if followed or distinguished:
                    with st.expander("📚 תקדימים"):
                        if followed:
                            st.markdown("**נעקבו:**")
                            for f in followed:
                                st.markdown(f"  ✅ {f[:150]}")
                        if distinguished:
                            st.markdown("**אובחנו:**")
                            for d in distinguished:
                                st.markdown(f"  ❌ {d[:150]}")


# ----- Cross-Document Synthesis -----
elif page == "🔄 סינתזה חוצת-מסמכים":
    st.title("🔄 סינתזה חוצת-מסמכים")
    st.markdown("---")
    st.markdown("סינתזה ואיחוד של כל המסמכים שנותחו: דפוסים, סתירות, תקדימים משותפים.")

    analysis_files = _load_analysis_files()
    if len(analysis_files) < 1:
        st.info("יש לנתח לפחות מסמך אחד.")
    else:
        st.write(f"**{len(analysis_files)} מסמכים** מנותחים זמינים")
        use_llm = st.checkbox("השתמש ב-LLM לסינתזה מעמיקה", value=True, key="synth_llm")

        if st.button("🔄 בצע סינתזה", type="primary"):
            with st.spinner("מבצע סינתזה חוצת-מסמכים..."):
                result = synthesize(use_llm=use_llm)

            st.success(f"סינתזה של {result.get('total_documents', 0)} מסמכים הושלמה!")

            st.markdown("### 📝 סיכום מנהלים")
            st.write(result.get("executive_summary", "לא זמין"))

            findings = result.get("key_findings", [])
            if findings:
                st.markdown("### 🔍 ממצאים מרכזיים")
                for f in findings:
                    st.markdown(f"- {f}")

            clusters = result.get("argument_clusters", [])
            if clusters:
                st.markdown("### 📂 אשכולות טענות")
                for c in clusters:
                    with st.expander(f"{c.get('theme', '?')} ({c.get('frequency', 0)} טענות)"):
                        for a in c.get("arguments", []):
                            st.markdown(f"- {a}")
                        st.caption(f"מקורות: {', '.join(c.get('source_documents', []))}")

            contradictions = result.get("contradictions", [])
            if contradictions:
                st.markdown("### ⚠️ סתירות ומתחים")
                for c in contradictions:
                    with st.expander(f"🔴 {c.get('topic', '?')} – {c.get('significance', '')}"):
                        st.markdown(f"**{c.get('document_a', '')}:** {c.get('position_a', '')}")
                        st.markdown(f"**{c.get('document_b', '')}:** {c.get('position_b', '')}")

            network = result.get("precedent_network", {})
            most_cited = network.get("most_cited_cases", [])
            if most_cited:
                st.markdown("### 🏛️ תקדימים מצוטטים ביותר")
                for item in most_cited[:10]:
                    case = item.get("case", "?")
                    docs = item.get("cited_by", [])
                    st.markdown(f"- **{case}** ← מצוטט ב-{len(docs)} מסמכים: {', '.join(docs)}")

            principles = result.get("recurring_principles", [])
            if principles:
                st.markdown("### 📐 עקרונות חוזרים")
                for p in principles:
                    st.markdown(f"- {p}")


# ----- Document Comparison -----
elif page == "⚖️ השוואת מסמכים":
    st.title("⚖️ השוואת מסמכים")
    st.markdown("---")

    analysis_files = _load_analysis_files()
    if len(analysis_files) < 2:
        st.info("נדרשים לפחות 2 מסמכים מנותחים להשוואה.")
    else:
        names = [f.stem.replace("_full_analysis", "") for f in analysis_files]

        col1, col2 = st.columns(2)
        with col1:
            file_a = st.selectbox("מסמך א'", names, key="cmp_a")
        with col2:
            remaining = [n for n in names if n != file_a]
            file_b = st.selectbox("מסמך ב'", remaining, key="cmp_b")

        if st.button("🔄 השווה", type="primary"):
            with st.spinner("משווה מסמכים..."):
                result = compare_documents(file_a, file_b)

            if result:
                st.success("ההשוואה הושלמה!")

                c1, c2, c3 = st.columns(3)
                with c1:
                    st.metric("דמיון טקסטואלי", f"{result.text_similarity:.1%}")
                with c2:
                    st.metric("חפיפת אזכורים", f"{result.citation_overlap_ratio:.1%}")
                with c3:
                    st.metric("מונחים משותפים", len(result.shared_legal_terms))

                st.markdown(f"**סיכום:** {result.summary}")

                if result.shared_cases:
                    with st.expander(f"פסקי דין משותפים ({len(result.shared_cases)})"):
                        for c in result.shared_cases:
                            st.markdown(f"- {c}")

                if result.shared_statutes:
                    with st.expander(f"חוקים משותפים ({len(result.shared_statutes)})"):
                        for s in result.shared_statutes:
                            st.markdown(f"- {s}")

                if result.shared_legal_terms:
                    with st.expander(f"מונחים משפטיים משותפים ({len(result.shared_legal_terms)})"):
                        st.write(", ".join(result.shared_legal_terms))
            else:
                st.error("ההשוואה נכשלה. ודא ששני המסמכים נותחו.")


# ----- Q&A -----
elif page == "❓ שאלות משפטיות":
    st.title("❓ שאלות משפטיות")
    st.markdown("---")

    if not cfg.has_any_llm:
        st.error("❌ נדרש API key של OpenAI או Anthropic כדי לשאול שאלות.")
    else:
        st.markdown("שאל שאלה משפטית והמערכת תחפש במסמכים שנטענו ותענה על בסיס התוכן שלהם.")

        question = st.text_area("השאלה שלך:", placeholder="לדוגמה: מה קבע בית המשפט בנוגע לרשלנות?", height=100)
        top_k = st.slider("מספר מסמכים לאחזור", 1, 10, cfg.TOP_K_RESULTS)

        if st.button("🔍 שאל", type="primary") and question:
            with st.spinner("מחפש ומנתח..."):
                result = ask(question, top_k=top_k)

            st.markdown("### 💬 תשובה")
            st.write(result.answer)

            if result.sources:
                st.markdown("### 📎 מקורות")
                for i, src in enumerate(result.sources, 1):
                    with st.expander(f"מקור {i}: {src['source']} (ציון: {src['score']:.2f})"):
                        st.text(src.get("preview", ""))

            if result.provider:
                st.caption(f"Provider: {result.provider} | Confidence: {result.confidence:.0%}")


# ----- Semantic Search -----
elif page == "🔍 חיפוש סמנטי":
    st.title("🔍 חיפוש סמנטי")
    st.markdown("---")

    st.markdown("חפש קטעים רלוונטיים במאגר המסמכים על בסיס משמעות (לא רק מילים).")

    query = st.text_input("שאילתת חיפוש:", placeholder="רשלנות רפואית פיצויים")
    top_k = st.slider("מספר תוצאות", 1, 20, 5, key="search_k")

    if st.button("🔍 חפש", type="primary") and query:
        from src.vector_store import search
        with st.spinner("מחפש..."):
            results = search(query, top_k=top_k)

        if results:
            st.success(f"נמצאו {len(results)} תוצאות")
            for i, r in enumerate(results, 1):
                score_pct = r["score"] * 100
                with st.expander(f"#{i} – {r['source']} (רלוונטיות: {score_pct:.0f}%)"):
                    st.text(r["text"][:1000])
        else:
            st.warning("לא נמצאו תוצאות. ודא שנטענו מסמכים למערכת.")


# ----- Client Explanation -----
elif page == "👤 הסבר ללקוח":
    st.title("👤 הסבר ללקוח")
    st.markdown("---")
    st.markdown("הפקת הסבר בשפה פשוטה ללקוח (שאינו משפטן) על המסמך והמשמעויות.")

    analysis_files = _load_analysis_files()
    if not analysis_files:
        st.info("אין מסמכים מנותחים.")
    else:
        selected = st.selectbox(
            "בחר מסמך",
            analysis_files,
            format_func=lambda x: x.stem.replace("_full_analysis", ""),
            key="explain_select",
        )

        client_role = st.text_input("תפקיד הלקוח (אופציונלי):", placeholder="תובע / נתבע / צד שלישי")
        use_llm = st.checkbox("השתמש ב-LLM להסבר מעמיק", value=True, key="explain_llm")

        if selected and st.button("👤 הפק הסבר ללקוח", type="primary"):
            file_name = selected.stem.replace("_full_analysis", "")
            with st.spinner("מייצר הסבר ללקוח..."):
                result = explain_for_client(file_name, client_context=client_role, use_llm=use_llm)

            if "error" in result:
                st.error(result["error"])
            else:
                st.success("ההסבר מוכן!")

                st.markdown("### 📄 מה זה המסמך הזה?")
                st.write(result.get("what_is_this", ""))

                st.markdown("### 📖 מה קרה?")
                st.write(result.get("what_happened", ""))

                st.markdown("### ⚖️ מה הוחלט?")
                st.write(result.get("what_decided", ""))

                st.markdown("### 💡 מה זה אומר בשבילך?")
                st.write(result.get("what_it_means", ""))

                st.markdown("### 🎯 שורה תחתונה")
                st.info(result.get("bottom_line", ""))

                steps = result.get("next_steps", [])
                if steps:
                    st.markdown("### ✅ מה עושים עכשיו?")
                    for i, step in enumerate(steps, 1):
                        st.markdown(f"{i}. {step}")

                col1, col2 = st.columns(2)
                with col1:
                    risks = result.get("risks", [])
                    if risks:
                        st.markdown("### ⚠️ סיכונים")
                        for r in risks:
                            st.markdown(f"- {r}")
                with col2:
                    opps = result.get("opportunities", [])
                    if opps:
                        st.markdown("### 🌟 הזדמנויות")
                        for o in opps:
                            st.markdown(f"- {o}")

                if result.get("timeline_summary"):
                    st.markdown("### ⏰ לוחות זמנים")
                    st.write(result["timeline_summary"])

                if result.get("cost_implications"):
                    st.markdown("### 💰 עלויות")
                    st.write(result["cost_implications"])


# ----- Risk Analysis -----
elif page == "📊 ניתוח סיכונים":
    st.title("📊 ניתוח סיכונים וחוזק טענות")
    st.markdown("---")
    st.markdown("הערכת חוזק טענות, זיהוי סיכונים, הסתברות הצלחה, ואפשרויות אסטרטגיות.")

    analysis_files = _load_analysis_files()
    if not analysis_files:
        st.info("אין מסמכים מנותחים.")
    else:
        selected = st.selectbox(
            "בחר מסמך",
            analysis_files,
            format_func=lambda x: x.stem.replace("_full_analysis", ""),
            key="risk_select",
        )

        use_llm = st.checkbox("השתמש ב-LLM לניתוח מעמיק", value=True, key="risk_llm")

        if selected and st.button("📊 נתח סיכונים", type="primary"):
            file_name = selected.stem.replace("_full_analysis", "")
            with st.spinner("מנתח סיכונים..."):
                result = analyze_document_risk(file_name, use_llm=use_llm)

            if "error" in result:
                st.error(result["error"])
            else:
                st.success("ניתוח סיכונים הושלם!")

                STRENGTH_MAP = {"strong": ("🟢", "חזק"), "moderate": ("🟡", "בינוני"), "weak": ("🔴", "חלש")}
                RISK_MAP = {"high": ("🔴", "גבוה"), "medium": ("🟡", "בינוני"), "low": ("🟢", "נמוך")}

                c1, c2, c3 = st.columns(3)
                strength = result.get("overall_strength", "")
                s_icon, s_text = STRENGTH_MAP.get(strength, ("⚪", strength))
                with c1:
                    st.metric(f"{s_icon} חוזק כללי", s_text)
                with c2:
                    st.metric("📈 הסתברות הצלחה", f"{result.get('success_probability', 0):.0%}")
                risk_level = result.get("overall_risk_level", "")
                r_icon, r_text = RISK_MAP.get(risk_level, ("⚪", risk_level))
                with c3:
                    st.metric(f"{r_icon} רמת סיכון", r_text)

                assessments = result.get("argument_assessments", [])
                if assessments:
                    st.markdown("### 📊 הערכת טענות")
                    for a in assessments:
                        a_strength = a.get("strength", "")
                        a_icon, a_text = STRENGTH_MAP.get(a_strength, ("⚪", a_strength))
                        with st.expander(f"{a_icon} {a.get('argument', '?')[:80]} – {a_text}"):
                            if a.get("weaknesses"):
                                st.markdown("**חולשות:**")
                                for w in a["weaknesses"]:
                                    st.markdown(f"  - {w}")
                            if a.get("counter_arguments"):
                                st.markdown("**טענות נגד:**")
                                for ca in a["counter_arguments"]:
                                    st.markdown(f"  - {ca}")
                            if a.get("recommendation"):
                                st.info(f"💡 {a['recommendation']}")

                risks = result.get("risks", [])
                if risks:
                    st.markdown("### ⚠️ סיכונים")
                    for r in risks:
                        r_prob = r.get("probability", "")
                        ri, rt = RISK_MAP.get(r_prob, ("⚪", r_prob))
                        st.markdown(f"- {ri} **{r.get('risk', '')}**")
                        if r.get("mitigation"):
                            st.caption(f"  הפחתה: {r['mitigation']}")

                options = result.get("strategic_options", [])
                if options:
                    st.markdown("### 💡 אפשרויות אסטרטגיות")
                    for o in options:
                        rec_badge = " ⭐" if o.get("recommended") else ""
                        with st.expander(f"{o.get('strategy', '?')}{rec_badge}"):
                            col_pro, col_con = st.columns(2)
                            with col_pro:
                                st.markdown("**יתרונות:**")
                                for p in o.get("pros", []):
                                    st.markdown(f"  ✅ {p}")
                            with col_con:
                                st.markdown("**חסרונות:**")
                                for c in o.get("cons", []):
                                    st.markdown(f"  ❌ {c}")
                            if o.get("estimated_duration"):
                                st.caption(f"⏱️ {o['estimated_duration']} | 💰 {o.get('estimated_cost_level', '?')}")

                if result.get("primary_recommendation"):
                    st.markdown("### 🎯 המלצה מרכזית")
                    st.info(result["primary_recommendation"])

                warnings = result.get("warnings", [])
                if warnings:
                    st.markdown("### 🚨 אזהרות")
                    for w in warnings:
                        st.warning(w)


# ----- Collaborative Reasoning -----
elif page == "🧠 חשיבה משותפת":
    st.title("🧠 חשיבה משפטית משותפת")
    st.markdown("---")
    st.markdown("עבוד יחד עם ה-AI לניתוח סוגיות משפטיות, בדיקת השערות, וגיבוש אסטרטגיה.")

    if not cfg.has_any_llm:
        st.error("❌ נדרש API key של OpenAI או Anthropic למצב חשיבה משותפת.")
    else:
        # Session state
        if "collab_session" not in st.session_state:
            st.session_state.collab_session = None
        if "collab_history" not in st.session_state:
            st.session_state.collab_history = []

        # Mode selection
        mode_options = {
            "analyze": "🔍 ניתוח כללי",
            "devils_advocate": "😈 פרקליט השטן",
            "strengthen": "💪 חיזוק טענות",
            "what_if": "🔮 מה אם? (תרחישים)",
            "irac": "📐 ניתוח IRAC",
            "strategy": "🎯 אסטרטגיה",
        }
        mode = st.selectbox("מצב עבודה:", list(mode_options.keys()), format_func=lambda x: mode_options[x])

        # Optional document context
        analysis_files = _load_analysis_files()
        context_text = ""
        if analysis_files:
            doc_option = st.selectbox(
                "מסמך להקשר (אופציונלי):",
                ["ללא"] + [f.stem.replace("_full_analysis", "") for f in analysis_files],
                key="collab_doc",
            )
            if doc_option != "ללא":
                analysis_path = cfg.OUTPUT_DIR / f"{doc_option}_full_analysis.json"
                if analysis_path.exists():
                    with open(analysis_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    llm = data.get("llm_analysis") or {}
                    context_text = llm.get("summary_hebrew", "")
                    if context_text:
                        st.info(f"📄 הקשר: {context_text[:200]}...")

        # Start session if needed
        if st.session_state.collab_session is None:
            from src.collaborative import start_session
            st.session_state.collab_session = start_session(context=context_text)

        # Input
        user_input = st.text_area("שאלה / טענה / בקשה:", height=100, key="collab_input")

        col_ask, col_hyp, col_clear = st.columns(3)
        with col_ask:
            ask_btn = st.button("💬 שלח", type="primary")
        with col_hyp:
            hyp_btn = st.button("🔬 בדוק השערה")
        with col_clear:
            if st.button("🗑️ נקה שיחה"):
                from src.collaborative import start_session
                st.session_state.collab_session = start_session(context=context_text)
                st.session_state.collab_history = []
                st.rerun()

        if ask_btn and user_input:
            from src.collaborative import think_together
            with st.spinner("חושב..."):
                response = think_together(
                    st.session_state.collab_session,
                    user_input,
                    mode=mode,
                    document_context=context_text,
                )
            st.session_state.collab_history.append(("user", user_input))
            st.session_state.collab_history.append(("agent", response))

        if hyp_btn and user_input:
            from src.collaborative import test_hypothesis
            with st.spinner("בודק השערה..."):
                hyp_result = test_hypothesis(
                    st.session_state.collab_session,
                    user_input,
                    document_context=context_text,
                )
            ASSESS_ICONS = {"supported": "✅ נתמכת", "refuted": "❌ נסתרת", "inconclusive": "❓ לא חד-משמעי"}
            response = (
                f"**בדיקת השערה:** {user_input}\n\n"
                f"**תוצאה:** {ASSESS_ICONS.get(hyp_result.assessment, hyp_result.assessment)} "
                f"(ביטחון: {hyp_result.confidence:.0%})\n\n"
                f"**הנמקה:** {hyp_result.reasoning}"
            )
            st.session_state.collab_history.append(("user", f"[השערה] {user_input}"))
            st.session_state.collab_history.append(("agent", response))

        # Display conversation
        if st.session_state.collab_history:
            st.markdown("### 💬 שיחה")
            for role, content in st.session_state.collab_history:
                if role == "user":
                    st.markdown(f"**🧑 אתה:** {content}")
                else:
                    st.markdown(f"**🤖 ניתוח:**")
                    st.write(content)
                st.markdown("---")


# ----- Report Generation -----
elif page == "📝 הפקת דוחות":
    st.title("📝 הפקת דוחות")
    st.markdown("---")

    analysis_files = _load_analysis_files()
    if not analysis_files:
        st.info("אין מסמכים מנותחים.")
    else:
        selected = st.selectbox(
            "בחר מסמך",
            analysis_files,
            format_func=lambda x: x.stem.replace("_full_analysis", ""),
            key="report_select",
        )

        if selected and st.button("📝 הפק דוח תמצית", type="primary"):
            file_name = selected.stem.replace("_full_analysis", "")
            with st.spinner("מייצר דוח..."):
                report_path = generate_report(file_name)

            if report_path:
                st.success(f"✅ הדוח נשמר: {report_path}")

                # Show report content with download buttons
                try:
                    report_text = Path(report_path).read_text(encoding="utf-8")
                    dl_c1, dl_c2 = st.columns(2)
                    with dl_c1:
                        st.download_button(
                            "⬇️ הורד MD",
                            data=report_text,
                            file_name=Path(report_path).name,
                            mime="text/markdown",
                            key="dl_new_md",
                        )
                    with dl_c2:
                        st.download_button(
                            "⬇️ הורד TXT",
                            data=report_text,
                            file_name=Path(report_path).name.replace(".md", ".txt"),
                            mime="text/plain",
                            key="dl_new_txt",
                        )
                    st.markdown("---")
                    st.markdown(report_text)
                except Exception:
                    pass
            else:
                st.error("הפקת הדוח נכשלה.")

        # Show existing reports
        reports_dir = cfg.OUTPUT_DIR / "reports"
        if reports_dir.exists():
            existing = list(reports_dir.glob("*.md"))
            if existing:
                st.markdown("---")
                st.subheader("דוחות קיימים")
                for rp in existing:
                    report_content = rp.read_text(encoding="utf-8")
                    with st.expander(f"📄 {rp.name}"):
                        st.markdown(report_content)
                        dl_col1, dl_col2 = st.columns(2)
                        with dl_col1:
                            st.download_button(
                                "⬇️ הורד MD",
                                data=report_content,
                                file_name=rp.name,
                                mime="text/markdown",
                                key=f"dl_md_{rp.name}",
                            )
                        with dl_col2:
                            # Generate simple text/plain download as alternative
                            st.download_button(
                                "⬇️ הורד TXT",
                                data=report_content,
                                file_name=rp.name.replace(".md", ".txt"),
                                mime="text/plain",
                                key=f"dl_txt_{rp.name}",
                            )

# ===================================================================
#  📆 מחשבון מועדים
# ===================================================================
elif page == "📆 מחשבון מועדים":
    st.title("📆 מחשבון מועדים משפטיים")
    st.markdown("---")
    st.markdown("חשב מועד אחרון לפעולה משפטית על בסיס לוחות הזמנים הקבועים בחוק.")

    from src.legal_knowledge import PROCEDURAL_DEADLINES, calculate_deadline

    # Show available deadlines as a reference table
    with st.expander("📋 טבלת מועדים מלאה"):
        for key, info in PROCEDURAL_DEADLINES.items():
            label = key.replace("_", " ")
            st.markdown(
                f"- **{label}**: {info['deadline']} ({info.get('from', '')}) — {info.get('basis', '')}"
            )

    st.markdown("---")
    col1, col2 = st.columns(2)
    with col1:
        action_options = {k.replace("_", " "): k for k in PROCEDURAL_DEADLINES}
        selected_label = st.selectbox("בחר פעולה משפטית", list(action_options.keys()), key="deadline_action")
        action_key = action_options[selected_label]
    with col2:
        from_date = st.date_input("תאריך התחלה", key="deadline_from")

    if st.button("📆 חשב מועד", type="primary"):
        date_str = from_date.strftime("%d/%m/%Y")
        result = calculate_deadline(action_key, date_str)

        if result is None:
            st.error("❌ לא ניתן לחשב – בדוק את הפרמטרים.")
        elif not result.get("calculable", True):
            st.warning(f"⚠️ מועד לא ניתן לחישוב מספרי: **{result['deadline']}**")
            st.info(f"📝 {result.get('note', '')} — מקור: {result.get('basis', '')}")
        else:
            if result["is_expired"]:
                st.error(f"🚨 המועד חלף! (לפני {abs(result['days_remaining'])} ימים)")
            elif result["is_urgent"]:
                st.warning(f"⏰ דחוף! נותרו {result['days_remaining']} ימים בלבד")
            else:
                st.success(f"✅ נותרו {result['days_remaining']} ימים")

            m1, m2, m3 = st.columns(3)
            m1.metric("📅 מועד אחרון", result["deadline_date"])
            m2.metric("📊 סה\"כ ימים", result["days_total"])
            m3.metric("⏳ ימים שנותרו", result["days_remaining"])

            st.info(f"📝 {result.get('note', '')} — מקור: {result.get('basis', '')}")

# ===================================================================
#  🕸️ רשת אזכורים
# ===================================================================
elif page == "🕸️ רשת אזכורים":
    st.title("🕸️ רשת אזכורים חוצת-מסמכים")
    st.markdown("---")
    st.markdown("מפת אזכורים משותפים בין כל המסמכים שנותחו.")

    analysis_files = _load_analysis_files()
    if not analysis_files:
        st.info("אין מסמכים מנותחים.")
    else:
        # Collect all citations from all documents
        docs_citations: dict[str, list[str]] = {}
        all_citations: dict[str, list[str]] = {}  # citation -> list of doc names

        for af in analysis_files:
            data = _load_analysis(af)
            doc_name = af.stem.replace("_full_analysis", "")
            citations_data = data.get("citations", [])

            doc_cite_list = []
            # citations is a list of citation dicts
            if isinstance(citations_data, list):
                for c in citations_data:
                    raw = c if isinstance(c, str) else c.get("raw", str(c))
                    doc_cite_list.append(raw)
                    all_citations.setdefault(raw, []).append(doc_name)
            elif isinstance(citations_data, dict):
                # Fallback: dict with cases/statutes keys
                for key in ("cases", "statutes", "regulations", "references"):
                    for c in citations_data.get(key, []):
                        raw = c if isinstance(c, str) else c.get("raw", str(c))
                        doc_cite_list.append(raw)
                        all_citations.setdefault(raw, []).append(doc_name)

            docs_citations[doc_name] = doc_cite_list

        # Stats
        total_unique = len(all_citations)
        shared = {k: v for k, v in all_citations.items() if len(v) > 1}

        c1, c2, c3 = st.columns(3)
        c1.metric("📄 מסמכים", len(docs_citations))
        c2.metric("📜 אזכורים ייחודיים", total_unique)
        c3.metric("🔗 אזכורים משותפים", len(shared))

        # Shared citations table
        if shared:
            st.subheader("🔗 אזכורים המופיעים ביותר ממסמך אחד")
            sorted_shared = sorted(shared.items(), key=lambda x: len(x[1]), reverse=True)
            for cite, docs in sorted_shared:
                doc_list = ", ".join(docs)
                st.markdown(f"- **{cite}** — {len(docs)} מסמכים: {doc_list}")
        else:
            st.info("אין אזכורים משותפים בין מסמכים.")

        # Per-document breakdown
        st.markdown("---")
        st.subheader("📄 אזכורים לפי מסמך")
        for doc_name, cites in docs_citations.items():
            with st.expander(f"📄 {doc_name} ({len(cites)} אזכורים)"):
                if cites:
                    for c in cites:
                        is_shared = c in shared
                        prefix = "🔗" if is_shared else "📜"
                        st.markdown(f"- {prefix} {c}")
                else:
                    st.caption("אין אזכורים.")

# ===================================================================
#  💰 שימוש ועלויות
# ===================================================================
elif page == "💰 שימוש ועלויות":
    st.title("💰 שימוש ב-LLM ועלויות")
    st.markdown("---")
    st.markdown("מעקב אחר קריאות LLM, טוקנים ועלויות בסשן הנוכחי.")

    usage = get_token_usage()

    if usage["total_calls"] == 0:
        st.info("🔕 אין עדיין קריאות LLM בסשן הנוכחי.")
    else:
        # Summary metrics
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("📞 קריאות", usage["total_calls"])
        m2.metric("📥 טוקני קלט", f"{usage['total_prompt_tokens']:,}")
        m3.metric("📤 טוקני פלט", f"{usage['total_completion_tokens']:,}")
        m4.metric("💵 עלות", f"${usage['total_cost_usd']:.4f}")

        # Breakdown table
        st.markdown("---")
        st.subheader("📊 פירוט קריאות")

        import pandas as pd
        rows = []
        for call in usage.get("calls", []):
            rows.append({
                "זמן": call.get("timestamp", ""),
                "מודל": call.get("model", "?"),
                "טוקני קלט": call.get("prompt_tokens", 0),
                "טוקני פלט": call.get("completion_tokens", 0),
                "עלות $": f"${call.get('cost_usd', 0):.6f}",
            })

        if rows:
            df = pd.DataFrame(rows)
            st.dataframe(df, width='stretch', hide_index=True)

        # Reset button
        st.markdown("---")
        from src.llm_analyzer import reset_token_usage
        if st.button("🔄 אפס מונים", key="reset_usage"):
            reset_token_usage()
            st.success("✅ מונים אופסו.")
            st.rerun()
