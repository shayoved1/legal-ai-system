"""
Israeli Legal Citation Parser.

Extracts, parses, and normalizes all types of Israeli legal citations:
  - Case citations: ע"א 1234/05, בג"ץ 567/89, רע"א 2345/10
  - Legislation: חוק החוזים (תרופות), התשל"א-1970, סעיף 10
  - Regulations: תקנות סדר הדין האזרחי, התשמ"ד-1984
  - Secondary references: פ"ד, דינים, נבו, תק-על
"""
from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field

logger = logging.getLogger("LegalAgent.Citations")


# ===================================================================
#  DATA STRUCTURES
# ===================================================================

@dataclass
class Citation:
    """A parsed legal citation."""
    raw: str                              # Original text as found
    citation_type: str                    # case / statute / regulation / section / reference
    case_type: str = ""                   # ע"א, בג"ץ, ת"א, etc.
    case_number: str = ""                 # 1234/05
    year: str = ""                        # Year from number or Hebrew year
    parties: str = ""                     # פלוני נ' אלמוני
    court: str = ""                       # Court name if mentioned
    statute_name: str = ""               # חוק שם
    section_number: str = ""             # Section/clause number
    subsection: str = ""                 # Subsection (סעיף קטן)
    publication: str = ""                # פ"ד, דינים, נבו
    volume_page: str = ""               # כרך/עמוד
    normalized: str = ""                 # Normalized form
    position: int = 0                    # Character position in source text
    confidence: float = 1.0


@dataclass
class CitationResult:
    """Complete result of citation extraction from a document."""
    cases: list[Citation] = field(default_factory=list)
    statutes: list[Citation] = field(default_factory=list)
    regulations: list[Citation] = field(default_factory=list)
    sections: list[Citation] = field(default_factory=list)
    references: list[Citation] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.cases) + len(self.statutes) + len(self.regulations) + len(self.sections) + len(self.references)

    @property
    def all_citations(self) -> list[Citation]:
        return self.cases + self.statutes + self.regulations + self.sections + self.references

    def summary(self) -> dict:
        return {
            "total": self.total,
            "cases": len(self.cases),
            "statutes": len(self.statutes),
            "regulations": len(self.regulations),
            "sections": len(self.sections),
            "references": len(self.references),
            "unique_statutes": list(set(c.statute_name for c in self.statutes if c.statute_name)),
            "unique_cases": list(set(f"{c.case_type} {c.case_number}" for c in self.cases if c.case_number)),
        }


# ===================================================================
#  NEVO LINK BUILDER
# ===================================================================

def build_nevo_link(citation: Citation) -> str:
    """
    Build a Nevo search URL for a citation.

    Returns a URL that searches Nevo for the citation text.
    For case citations (ע"א 1234/05), uses the case search.
    For statutes, uses the legislation search.
    """
    import urllib.parse

    base_url = "https://www.nevo.co.il/psika_word/"

    if citation.citation_type == "case" and citation.case_number:
        # Direct case search
        query = f"{citation.case_type} {citation.case_number}"
        return f"https://www.nevo.co.il/psika_word/{urllib.parse.quote(query)}"
    elif citation.citation_type == "statute" and citation.statute_name:
        query = citation.statute_name
        return f"https://www.nevo.co.il/law_word/{urllib.parse.quote(query)}"
    else:
        # Generic search
        query = citation.raw
        return f"https://www.nevo.co.il/search?q={urllib.parse.quote(query)}"


# ===================================================================
#  CASE TYPE PATTERNS
# ===================================================================

# All Israeli case type prefixes (with and without quotes)
CASE_TYPES = {
    'ע"א': "ערעור אזרחי",
    'ע"פ': "ערעור פלילי",
    'בג"ץ': "בית משפט גבוה לצדק",
    'בג"צ': "בית משפט גבוה לצדק",
    'רע"א': "רשות ערעור אזרחי",
    'רע"פ': "רשות ערעור פלילי",
    'דנ"א': "דיון נוסף אזרחי",
    'דנ"פ': "דיון נוסף פלילי",
    'ת"א': "תביעה אזרחית",
    'ת"פ': "תיק פלילי",
    'ה"פ': "המרצת פתיחה",
    'בש"א': "בקשה אזרחית",
    'בש"פ': "בקשה פלילית",
    'עת"מ': "עתירה מנהלית",
    'ע"ע': "ערעור עבודה",
    'ד"מ': "דיון מהיר",
    'ת"ת': "תביעת תעבורה",
    'ת"ד': "תביעה דיירים",
    'תב"ע': "תביעת עבודה",
    'ע"ח': "ערעור חנינה",
    'בר"ע': "בקשת רשות ערעור",
    'תמ"ש': "תביעה משפחתית",
    'א"פ': "אישום פלילי",
    'חד"ש': "חדלות פירעון",
    'פש"ר': "פשיטת רגל",
    'תצ"ב': "תובענה ייצוגית",
}

# Build regex pattern for case types
_case_type_pattern = "|".join(re.escape(ct) for ct in sorted(CASE_TYPES.keys(), key=len, reverse=True))


# ===================================================================
#  REGEX PATTERNS
# ===================================================================

# Case citation: ע"א 1234/05 or ע"א 1234-05-17
CASE_CITATION_RE = re.compile(
    rf'(?P<type>{_case_type_pattern})\s*'
    r'(?P<number>\d{{1,6}}[/-]\d{{2,4}}(?:-\d{{1,2}})?)'
    r'(?:\s+(?P<parties>[^\n;,.]{3,60}?\s+נ[\'׳]\s+[^\n;,.]{3,60}?))?',
    re.UNICODE
)

# Broader case reference (just type + number, no parties required)
CASE_REF_SIMPLE_RE = re.compile(
    rf'(?P<type>{_case_type_pattern})\s*(?P<number>\d{{1,6}}[/-]\d{{2,4}}(?:-\d{{1,2}})?)',
    re.UNICODE
)

# Statute name pattern: חוק + name + optional year
STATUTE_RE = re.compile(
    r'(?P<name>חוק\s+[\u05D0-\u05EA][^\n,;]{2,60}?)'
    r'(?:,?\s*(?P<year>(?:התש["\u05D0-\u05EA]+"["\u05D0-\u05EA]+|התש[א-ת]{1,3})|[\d]{4}))?'
    r'(?:\s*-\s*(?P<civil_year>\d{4}))?',
    re.UNICODE
)

# Regulation pattern: תקנות + name
REGULATION_RE = re.compile(
    r'(?P<name>תקנות\s+[\u05D0-\u05EA][^\n,;]{2,60}?)'
    r'(?:,?\s*(?P<year>התש["\u05D0-\u05EA]+"["\u05D0-\u05EA]+|[\d]{4}))?'
    r'(?:\s*-\s*(?P<civil_year>\d{4}))?',
    re.UNICODE
)

# Pekuda (ordinance) pattern
ORDINANCE_RE = re.compile(
    r'(?P<name>פקודת\s+[\u05D0-\u05EA][^\n,;]{2,60}?)'
    r'(?:\s*\[נוסח\s+חדש\])?'
    r'(?:,?\s*(?P<year>[\d]{4}))?',
    re.UNICODE
)

# Section reference: סעיף 10, סעיף 10(א), ס' 10, סעיפים 10-15
SECTION_RE = re.compile(
    r'(?:סעיף|סעיפים|ס[\'׳])\s*(?P<number>\d+)'
    r'(?:\s*\((?P<subsection>[א-ת\d]+)\))?'
    r'(?:\s*-\s*(?P<range_end>\d+))?',
    re.UNICODE
)

# Publication references: פ"ד כח(1) 100
PUBLICATION_RE = re.compile(
    r'(?P<pub>פ"ד|דינים|נבו|תק-על|תק-עליון|תקדין|פד"י)'
    r'(?:\s+(?P<volume>[^\s,]{1,15}))?'
    r'(?:\s*,?\s*(?P<page>\d+))?',
    re.UNICODE
)

# Hebrew year pattern: התשל"א, התש"ף
HEBREW_YEAR_RE = re.compile(r'התש["\u05D0-\u05EA]+"?["\u05D0-\u05EA]*', re.UNICODE)


# ===================================================================
#  EXTRACTION FUNCTIONS
# ===================================================================

def extract_case_citations(text: str) -> list[Citation]:
    """Extract all case law citations from text."""
    citations = []
    seen = set()

    for match in CASE_REF_SIMPLE_RE.finditer(text):
        case_type = match.group("type")
        case_num = match.group("number")
        key = f"{case_type} {case_num}"

        if key in seen:
            continue
        seen.add(key)

        # Try to find parties in surrounding text
        parties = ""
        full_match = CASE_CITATION_RE.search(text[max(0, match.start() - 5):match.end() + 100])
        if full_match and full_match.group("parties"):
            parties = full_match.group("parties").strip()

        # Extract year from case number
        year = ""
        if "/" in case_num:
            year = case_num.split("/")[-1]
            if len(year) == 2:
                year = f"{'19' if int(year) > 48 else '20'}{year}"
        elif "-" in case_num:
            parts = case_num.split("-")
            if len(parts) >= 2:
                year = parts[1] if len(parts[1]) == 4 else ""

        normalized = f"{case_type} {case_num}"
        if parties:
            normalized += f" {parties}"

        citations.append(Citation(
            raw=match.group(0),
            citation_type="case",
            case_type=case_type,
            case_number=case_num,
            year=year,
            parties=parties,
            normalized=normalized,
            position=match.start(),
        ))

    return citations


def extract_statute_citations(text: str) -> list[Citation]:
    """Extract all statute (חוק) citations from text."""
    citations = []
    seen = set()

    for match in STATUTE_RE.finditer(text):
        name = match.group("name").strip()
        # Clean up trailing conjunctions
        name = re.sub(r'\s+(ו?ה?של|אשר|כי|על|את|של)$', '', name)

        if name in seen or len(name) < 5:
            continue
        seen.add(name)

        year = match.group("year") or ""
        civil_year = match.group("civil_year") or ""

        citations.append(Citation(
            raw=match.group(0),
            citation_type="statute",
            statute_name=name,
            year=civil_year or year,
            normalized=f"{name}, {civil_year}" if civil_year else name,
            position=match.start(),
        ))

    return citations


def extract_regulation_citations(text: str) -> list[Citation]:
    """Extract all regulation (תקנות) citations."""
    citations = []
    seen = set()

    for pattern in [REGULATION_RE, ORDINANCE_RE]:
        for match in pattern.finditer(text):
            name = match.group("name").strip()
            name = re.sub(r'\s+(ו?ה?של|אשר|כי|על|את)$', '', name)

            if name in seen or len(name) < 5:
                continue
            seen.add(name)

            civil_year = match.group("civil_year") if "civil_year" in match.groupdict() else ""
            year = match.group("year") if "year" in match.groupdict() else ""

            citations.append(Citation(
                raw=match.group(0),
                citation_type="regulation",
                statute_name=name,
                year=civil_year or year or "",
                normalized=f"{name}, {civil_year}" if civil_year else name,
                position=match.start(),
            ))

    return citations


def extract_section_references(text: str) -> list[Citation]:
    """Extract all section/clause references (סעיף X)."""
    citations = []
    for match in SECTION_RE.finditer(text):
        number = match.group("number")
        subsection = match.group("subsection") or ""
        range_end = match.group("range_end") or ""

        normalized = f"סעיף {number}"
        if subsection:
            normalized += f"({subsection})"
        if range_end:
            normalized += f"-{range_end}"

        citations.append(Citation(
            raw=match.group(0),
            citation_type="section",
            section_number=number,
            subsection=subsection,
            normalized=normalized,
            position=match.start(),
        ))

    return citations


def extract_publication_references(text: str) -> list[Citation]:
    """Extract publication references (פ"ד, דינים, etc.)."""
    citations = []
    for match in PUBLICATION_RE.finditer(text):
        pub = match.group("pub")
        volume = match.group("volume") or ""
        page = match.group("page") or ""

        normalized = pub
        if volume:
            normalized += f" {volume}"
        if page:
            normalized += f", {page}"

        citations.append(Citation(
            raw=match.group(0),
            citation_type="reference",
            publication=pub,
            volume_page=f"{volume} {page}".strip(),
            normalized=normalized,
            position=match.start(),
        ))

    return citations


# ===================================================================
#  MAIN EXTRACTION
# ===================================================================

def extract_all_citations(text: str) -> CitationResult:
    """
    Extract all legal citations from a document.

    Returns a CitationResult with categorized citations.
    """
    logger.info("Extracting citations from %d chars of text", len(text))

    result = CitationResult(
        cases=extract_case_citations(text),
        statutes=extract_statute_citations(text),
        regulations=extract_regulation_citations(text),
        sections=extract_section_references(text),
        references=extract_publication_references(text),
    )

    logger.info(
        "  Found %d citations: %d cases, %d statutes, %d regulations, %d sections, %d references",
        result.total,
        len(result.cases), len(result.statutes), len(result.regulations),
        len(result.sections), len(result.references),
    )

    return result


def get_cited_legislation(text: str) -> list[str]:
    """Get a deduplicated list of all legislation cited in the text."""
    result = extract_all_citations(text)
    laws = set()
    for c in result.statutes + result.regulations:
        if c.statute_name:
            laws.add(c.statute_name)
    return sorted(laws)


def get_cited_cases(text: str) -> list[dict]:
    """Get structured list of all case citations."""
    result = extract_all_citations(text)
    return [
        {
            "type": c.case_type,
            "type_full": CASE_TYPES.get(c.case_type, c.case_type),
            "number": c.case_number,
            "year": c.year,
            "parties": c.parties,
            "normalized": c.normalized,
        }
        for c in result.cases
    ]
