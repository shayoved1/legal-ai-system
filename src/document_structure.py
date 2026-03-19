"""
Israeli Legal Document Structure Analyzer.

Detects and parses the internal structure of legal documents:
  - Court rulings: header, background, arguments, discussion, ruling
  - Contracts: preamble, definitions, clauses, schedules
  - Briefs: introduction, facts, legal arguments, relief sought
  - Identifies numbered sections, sub-sections, and paragraphs
"""
from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field

logger = logging.getLogger("LegalAgent.Structure")


# ===================================================================
#  DATA STRUCTURES
# ===================================================================

@dataclass
class DocumentSection:
    """A detected section within a legal document."""
    section_type: str           # header / background / arguments / discussion / ruling / clause / etc.
    title: str                  # Section heading (if found)
    content: str                # Section text content
    start_pos: int              # Start position in source text
    end_pos: int                # End position
    level: int = 0              # Nesting level (0=top, 1=sub, etc.)
    number: str = ""            # Section number if applicable
    subsections: list["DocumentSection"] = field(default_factory=list)


@dataclass
class DocumentStructure:
    """Complete parsed structure of a document."""
    document_type: str = ""                     # ruling / contract / brief / motion / unknown
    sections: list[DocumentSection] = field(default_factory=list)
    header: DocumentSection | None = None       # Document header block
    total_sections: int = 0
    has_numbered_sections: bool = False
    has_clear_structure: bool = False

    def get_section(self, section_type: str) -> DocumentSection | None:
        """Get first section of a given type."""
        for s in self.sections:
            if s.section_type == section_type:
                return s
        return None

    def get_sections(self, section_type: str) -> list[DocumentSection]:
        """Get all sections of a given type."""
        return [s for s in self.sections if s.section_type == section_type]

    def summary(self) -> dict:
        return {
            "document_type": self.document_type,
            "total_sections": self.total_sections,
            "has_numbered_sections": self.has_numbered_sections,
            "has_clear_structure": self.has_clear_structure,
            "sections": [
                {"type": s.section_type, "title": s.title, "chars": len(s.content), "level": s.level}
                for s in self.sections
            ],
        }


# ===================================================================
#  SECTION HEADING PATTERNS – Court Rulings
# ===================================================================

RULING_SECTION_PATTERNS = [
    # Header / opening
    (r'(?:^|\n)\s*(?:בפני|לפני)\s+.{5,80}', "header", "כותרת"),
    (r'(?:^|\n)\s*(?:בעניין|בתיק)\s*:', "header", "כותרת"),
    (r'(?:^|\n)\s*(?:המבקש|התובע|המערער)\s*:', "parties", "צדדים"),
    (r'(?:^|\n)\s*(?:-\s*)?נ\s*(?:ג|\')\s*(?:ד|\')\s*-', "parties", "צדדים"),
    (r'(?:^|\n)\s*(?:המשיב|הנתבע|המשיבה)\s*:', "parties", "צדדים"),

    # Background / facts
    (r'(?:^|\n)\s*(?:רקע|העובדות|עובדות|רקע עובדתי|ההליך|תמצית העובדות)', "background", "רקע"),
    (r'(?:^|\n)\s*(?:מבוא|הקדמה|כללי)', "introduction", "מבוא"),

    # Arguments
    (r'(?:^|\n)\s*(?:טענות\s+(?:ה)?צדדים|טענות\s+(?:ה)?תובע|טענות\s+(?:ה)?נתבע)', "arguments", "טענות"),
    (r'(?:^|\n)\s*(?:טענות\s+(?:ה)?מבקש|טענות\s+(?:ה)?משיב)', "arguments", "טענות"),
    (r'(?:^|\n)\s*(?:טענות\s+(?:ה)?מערער|טענות\s+(?:ה)?מערערת)', "arguments", "טענות"),
    (r'(?:^|\n)\s*(?:תשובת|תגובת)\s+', "counter_arguments", "טענות נגד"),

    # Discussion / analysis
    (r'(?:^|\n)\s*(?:דיון|דיון והכרעה|ניתוח|הדיון)', "discussion", "דיון"),
    (r'(?:^|\n)\s*(?:המסגרת\s+המשפטית|המסגרת\s+הנורמטיבית|הדין\s+החל)', "legal_framework", "מסגרת משפטית"),
    (r'(?:^|\n)\s*(?:מן\s+הכלל\s+אל\s+הפרט|יישום)', "application", "יישום"),

    # Decision
    (r'(?:^|\n)\s*(?:הכרעה|הכרעת\s+דין|מסקנה|מסקנות|סיכום)', "decision", "הכרעה"),
    (r'(?:^|\n)\s*(?:פסק[\s-]?דין|גזר[\s-]?דין)', "ruling", "פסק דין"),
    (r'(?:^|\n)\s*(?:סוף[\s-]?דבר|אחרית[\s-]?דבר|לסיכום)', "conclusion", "סיכום"),
    (r'(?:^|\n)\s*(?:התוצאה|לאור\s+(?:כל\s+)?האמור)', "result", "תוצאה"),

    # Procedural
    (r'(?:^|\n)\s*(?:הוצאות|פסיקת\s+הוצאות|שכ"ט)', "costs", "הוצאות"),
    (r'(?:^|\n)\s*(?:ניתן\s+(?:היום|ביום|בתאריך))', "date_given", "תאריך"),
]

# ===================================================================
#  SECTION HEADING PATTERNS – Protocols
# ===================================================================

PROTOCOL_SECTION_PATTERNS = [
    (r'(?:^|\n)\s*(?:ב"כ\s+(?:ה)?תובע|ב"כ\s+(?:ה)?נתבע|ב"כ\s+(?:ה)?מבקש|ב"כ\s+(?:ה)?משיב)\s*:', "speaker", "דובר"),
    (r'(?:^|\n)\s*(?:עו"ד\s+\S+)\s*:', "speaker", "עורך דין"),
    (r'(?:^|\n)\s*(?:כב[\'׳]\s+)?(?:ה)?(?:שופט|שופטת)\s*:', "speaker", "שופט"),
    (r'(?:^|\n)\s*(?:העד|המומחה|העדה|המומחית)\s*:', "speaker", "עד"),
    (r'(?:^|\n)\s*(?:הדיון\s+נפתח|הדיון\s+נסגר|הדיון\s+הסתיים)', "procedural", "הליך"),
    (r'(?:^|\n)\s*(?:החלטה|החלטת\s+ביניים)\s*:', "interim_decision", "החלטה"),
]

# ===================================================================
#  SECTION HEADING PATTERNS – Affidavits
# ===================================================================

AFFIDAVIT_SECTION_PATTERNS = [
    (r'(?:^|\n)\s*(?:אני\s+הח"מ|אני\s+החתום)', "declarant", "מצהיר"),
    (r'(?:^|\n)\s*(?:אני\s+מצהיר|הנני\s+מצהיר|מצהירה\s+בזאת)', "declaration", "הצהרה"),
    (r'(?:^|\n)\s*(?:אישור\s+עורך?\s+דין|אימות\s+חתימה)', "verification", "אישור"),
]

# ===================================================================
#  SECTION HEADING PATTERNS – Contracts
# ===================================================================

CONTRACT_SECTION_PATTERNS = [
    (r'(?:^|\n)\s*(?:מבוא|הואיל)', "preamble", "מבוא"),
    (r'(?:^|\n)\s*(?:הגדרות|פרשנות)', "definitions", "הגדרות"),
    (r'(?:^|\n)\s*(?:תנאים\s+מוקדמים)', "conditions", "תנאים מוקדמים"),
    (r'(?:^|\n)\s*(?:תמורה|מחיר|תשלום)', "consideration", "תמורה"),
    (r'(?:^|\n)\s*(?:מצגים?\s+והתחייבויות|הצהרות)', "representations", "מצגים"),
    (r'(?:^|\n)\s*(?:אחריות|שיפוי)', "liability", "אחריות"),
    (r'(?:^|\n)\s*(?:סודיות|שמירת\s+סודיות)', "confidentiality", "סודיות"),
    (r'(?:^|\n)\s*(?:תקופה|תוקף)', "term", "תקופה"),
    (r'(?:^|\n)\s*(?:סיום|ביטול|הפסקה)', "termination", "סיום"),
    (r'(?:^|\n)\s*(?:שונות|הוראות\s+כלליות|כללי)', "miscellaneous", "שונות"),
    (r'(?:^|\n)\s*(?:סמכות\s+שיפוט|דין\s+חל)', "jurisdiction", "סמכות שיפוט"),
    (r'(?:^|\n)\s*(?:נספח|נספחים|תוספת)', "schedule", "נספח"),
    (r'(?:^|\n)\s*(?:חתימות)', "signatures", "חתימות"),
]

# ===================================================================
#  NUMBERED SECTION PATTERN
# ===================================================================

NUMBERED_SECTION_RE = re.compile(
    r'(?:^|\n)\s*'
    r'(?:'
    r'(?P<num>\d{1,3})\.\s+'               # 1. 2. 3.
    r'|(?P<heb_num>[א-ת])\.\s+'            # א. ב. ג.
    r'|\((?P<paren_num>\d{1,3})\)\s+'       # (1) (2) (3)
    r'|\((?P<paren_heb>[א-ת])\)\s+'         # (א) (ב) (ג)
    r')'
    r'(?P<content>.+?)(?=\n\s*(?:\d{1,3}\.|[א-ת]\.|\(\d{1,3}\)|\([א-ת]\))|$)',
    re.UNICODE | re.DOTALL
)


# ===================================================================
#  DOCUMENT TYPE DETECTION
# ===================================================================

def detect_document_type(text: str, file_name: str = "") -> str:
    """
    Detect the type of legal document based on structural cues and file name.
    """
    # Search in more text (first 5000 chars) for better detection
    text_search = text[:5000] if len(text) > 5000 else text

    # Scoring-based detection
    scores = {
        "ruling": 0,
        "contract": 0,
        "brief": 0,
        "motion": 0,
        "appeal": 0,
        "opinion": 0,
        "legislation": 0,
        "protocol": 0,
        "affidavit": 0,
    }

    # File name hints (strong signal)
    fn = file_name.lower() if file_name else ""
    name_hints = {
        "ruling": ["פסק דין", "פס\"ד", "גזר דין"],
        "motion": ["בקשה", "בקשת"],
        "brief": ["כתב תביעה", "כתב הגנה", "כתב ערעור", "כתב טענות"],
        "opinion": ["חוות דעת"],
        "appeal": ["ערעור"],
        "protocol": ["פרוטוקול", "דיון"],
        "contract": ["הסכם", "חוזה"],
        "legislation": ["חוק", "תקנות"],
        "affidavit": ["תצהיר"],
    }
    for doc_type, hints in name_hints.items():
        for hint in hints:
            if hint in fn:
                scores[doc_type] += 5  # File name is strong signal

    # Also check the word "החלטה" in file name
    if "החלטה" in fn:
        scores["ruling"] += 4  # Decisions are ruling-adjacent

    # Ruling indicators
    ruling_markers = ["פסק דין", "פסק-דין", "גזר דין", "הכרעת דין", "ניתן היום",
                      "בפני כב", "בפני השופט", "בפני הרכב", "בית משפט", "בית המשפט",
                      "מספר תיק", "ת\"א", "ת\"ט", "ע\"א", "בש\"א",
                      "התובע", "הנתבע", "המערער", "המשיב"]
    for m in ruling_markers:
        if m in text_search:
            scores["ruling"] += 2

    # Contract indicators
    contract_markers = ["הואיל ו", "הצדדים מסכימים", "ולראיה באו", "חתימות", "נספח א"]
    for m in contract_markers:
        if m in text_search:
            scores["contract"] += 3

    # Weaker contract markers (also appear in rulings about contracts)
    weak_contract = ["הסכם", "חוזה"]
    for m in weak_contract:
        if m in text_search:
            scores["contract"] += 1

    # Brief indicators
    brief_markers = ["כתב תביעה", "כתב הגנה", "כתב ערעור", "בית המשפט מתבקש",
                     "העובדות", "הסעדים", "עילת התביעה"]
    for m in brief_markers:
        if m in text_search:
            scores["brief"] += 3

    # Motion indicators
    motion_markers = ["בקשה ל", "צו מניעה", "צו ביניים", "סעד זמני",
                      "בית המשפט מתבקש", "עיון חוזר"]
    for m in motion_markers:
        if m in text_search:
            scores["motion"] += 2

    # Appeal indicators
    appeal_markers = ["ערעור על", "בית המשפט קמא", "פסק הדין של", "הערכאה הדיונית"]
    for m in appeal_markers:
        if m in text_search:
            scores["appeal"] += 3

    # Opinion indicators
    opinion_markers = ["חוות דעת", "לדעתי", "המלצה", "סיכום ממצאים",
                       "מומחה", "ממצאים"]
    for m in opinion_markers:
        if m in text_search:
            scores["opinion"] += 3

    # Legislation indicators
    leg_markers = ["סעיף 1", "פרק א", "חלק א", "תחילה ותחולה"]
    for m in leg_markers:
        if m in text_search:
            scores["legislation"] += 2
    # Weaker legislation marker
    if "חוק" in text_search:
        scores["legislation"] += 1

    # Protocol indicators
    protocol_markers = ["פרוטוקול", "הדיון נפתח", "ב\"כ התובע", "ב\"כ הנתבע",
                        "נכחו", "עורך דין", "הופיעו"]
    for m in protocol_markers:
        if m in text_search:
            scores["protocol"] += 2

    # Affidavit indicators
    affidavit_markers = ["תצהיר", "אני מצהיר", "אני הח\"מ", "הנני מצהיר"]
    for m in affidavit_markers:
        if m in text_search:
            scores["affidavit"] += 3

    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "unknown"
    return best


# ===================================================================
#  STRUCTURE PARSING
# ===================================================================

def _find_section_boundaries(text: str, patterns: list) -> list[tuple[int, str, str]]:
    """Find positions where sections begin, using heading patterns."""
    boundaries = []
    for pattern, section_type, label in patterns:
        for match in re.finditer(pattern, text, re.UNICODE | re.IGNORECASE):
            boundaries.append((match.start(), section_type, label))
    # Sort by position
    boundaries.sort(key=lambda x: x[0])
    return boundaries


def parse_structure(text: str, file_name: str = "") -> DocumentStructure:
    """
    Parse the internal structure of a legal document.

    Detects document type, finds section boundaries, and builds
    a structured representation.
    """
    doc_type = detect_document_type(text, file_name=file_name)
    logger.info("Document type detected: %s", doc_type)

    # Choose appropriate patterns
    if doc_type in ("ruling", "appeal"):
        patterns = RULING_SECTION_PATTERNS
    elif doc_type == "contract":
        patterns = CONTRACT_SECTION_PATTERNS
    elif doc_type == "protocol":
        patterns = RULING_SECTION_PATTERNS + PROTOCOL_SECTION_PATTERNS
    elif doc_type == "affidavit":
        patterns = RULING_SECTION_PATTERNS + AFFIDAVIT_SECTION_PATTERNS
    else:
        # Use all patterns
        patterns = RULING_SECTION_PATTERNS + CONTRACT_SECTION_PATTERNS + PROTOCOL_SECTION_PATTERNS

    # Find section boundaries
    boundaries = _find_section_boundaries(text, patterns)

    # Also detect numbered sections
    numbered_sections = list(NUMBERED_SECTION_RE.finditer(text))
    has_numbered = len(numbered_sections) > 3

    # Build sections
    sections = []
    if boundaries:
        for i, (pos, sec_type, label) in enumerate(boundaries):
            # Section content runs until next boundary (or end)
            end_pos = boundaries[i + 1][0] if i + 1 < len(boundaries) else len(text)
            content = text[pos:end_pos].strip()

            # Extract title (first line)
            first_line = content.split("\n")[0].strip()
            title = first_line[:100] if first_line else label

            sections.append(DocumentSection(
                section_type=sec_type,
                title=title,
                content=content,
                start_pos=pos,
                end_pos=end_pos,
                level=0,
            ))

    # If no structural sections found, try numbered paragraphs as sections
    if not sections and has_numbered and numbered_sections:
        for match in numbered_sections:
            num = (match.group('num') or match.group('heb_num')
                   or match.group('paren_num') or match.group('paren_heb') or "")
            content = match.group('content')
            sections.append(DocumentSection(
                section_type="paragraph",
                title=f"סעיף {num}" if num else "סעיף",
                content=content.strip(),
                start_pos=match.start(),
                end_pos=match.end(),
                level=0,
                number=num,
            ))

    # If still no sections, treat the whole text as a single section
    if not sections:
        sections.append(DocumentSection(
            section_type="body",
            title="תוכן המסמך",
            content=text,
            start_pos=0,
            end_pos=len(text),
            level=0,
        ))

    # Determine header
    header = None
    if sections and sections[0].section_type in ("header", "parties"):
        header = sections[0]

    structure = DocumentStructure(
        document_type=doc_type,
        sections=sections,
        header=header,
        total_sections=len(sections),
        has_numbered_sections=has_numbered,
        has_clear_structure=len(boundaries) >= 3,
    )

    logger.info(
        "  Structure: %d sections, numbered=%s, clear=%s",
        structure.total_sections,
        structure.has_numbered_sections,
        structure.has_clear_structure,
    )

    return structure


def extract_header_info(text: str) -> dict:
    """
    Extract header information from the beginning of a legal document.
    Returns dict with court, case_number, date, judges, parties.
    """
    # Look at the first ~1000 chars
    header = text[:1500]

    info = {
        "court": "",
        "case_number": "",
        "date": "",
        "judges": [],
        "plaintiff": "",
        "defendant": "",
    }

    # Court
    court_patterns = [
        (r'בית[\s-]?המשפט\s+העליון', "בית המשפט העליון"),
        (r'בית[\s-]?המשפט\s+המחוזי\s+(?:ב|ב-)?(\S+)', "בית המשפט המחוזי"),
        (r'בית[\s-]?משפט\s+(?:ה)?שלום\s+(?:ב|ב-)?(\S+)', "בית משפט השלום"),
        (r'בית[\s-]?הדין\s+(?:ה)?ארצי\s+לעבודה', "בית הדין הארצי לעבודה"),
        (r'בית[\s-]?הדין\s+(?:ה)?אזורי\s+לעבודה', "בית הדין האזורי לעבודה"),
        (r'בית[\s-]?המשפט\s+לענייני\s+משפחה', "בית המשפט לענייני משפחה"),
    ]
    for pattern, name in court_patterns:
        m = re.search(pattern, header)
        if m:
            info["court"] = name
            if m.lastindex and m.group(1):
                info["court"] += f" ב{m.group(1)}"
            break

    # Case number
    case_num_re = re.compile(r'(?:תיק|ת"א|ע"א|בג"ץ|רע"א|ת"פ)\s*(?:מס[\'׳]?\s*)?(\d+[/-]\d+(?:-\d+)?)')
    m = case_num_re.search(header)
    if m:
        info["case_number"] = m.group(1)

    # Date
    date_patterns = [
        r'(\d{1,2})[./](\d{1,2})[./](\d{4})',      # 01/01/2024
        r'(\d{1,2})\s+(?:ב)?(\S+)\s+(\d{4})',       # 1 בינואר 2024
    ]
    for dp in date_patterns:
        m = re.search(dp, header)
        if m:
            info["date"] = m.group(0)
            break

    # Judges
    judge_patterns = [
        r'(?:כב[\'׳]\s+)?(?:ה)?שופט(?:ת)?\s+(\S+\s+\S+)',
        r'(?:כב[\'׳]\s+)?(?:ה)?דיין(?:ת)?\s+(\S+\s+\S+)',
        r'בפני\s+(?:כב[\'׳]\s+)?(?:ה)?(?:שופט|שופטת|דיין|דיינת|נשיא)\s+(\S+\s+\S+)',
    ]
    for jp in judge_patterns:
        for m in re.finditer(jp, header):
            name = m.group(1).strip()
            if name and len(name) > 3 and name not in info["judges"]:
                info["judges"].append(name)

    # Parties
    party_patterns = [
        (r'(?:התובע(?:ת)?|המבקש(?:ת)?|המערער(?:ת)?)\s*[:\-]\s*(.+?)(?:\n|$)', "plaintiff"),
        (r'(?:הנתבע(?:ת)?|המשיב(?:ה)?)\s*[:\-]\s*(.+?)(?:\n|$)', "defendant"),
    ]
    for pattern, role in party_patterns:
        m = re.search(pattern, header)
        if m:
            info[role] = m.group(1).strip()[:100]

    return info
