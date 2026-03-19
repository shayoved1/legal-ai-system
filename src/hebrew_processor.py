"""
Hebrew Text Processor for Israeli Legal Documents.

Handles:
  - Hebrew abbreviation expansion (ע"ד → עורך דין, ביהמ"ש → בית המשפט)
  - Nikud (vowel marks) removal for normalization
  - RTL text cleanup and whitespace normalization
  - Legal Hebrew tokenization
  - Gematria and section number parsing
  - Text quality assessment
"""
from __future__ import annotations

import re
import unicodedata
import logging

logger = logging.getLogger("LegalAgent.Hebrew")


# ===================================================================
#  HEBREW LEGAL ABBREVIATIONS – comprehensive dictionary
# ===================================================================

LEGAL_ABBREVIATIONS: dict[str, str] = {
    # Court types
    'ביהמ"ש': "בית המשפט",
    'ביה"מ': "בית המשפט",
    'ביה"ד': "בית הדין",
    'בימ"ש': "בית משפט",
    'ביהמ"ש העליון': "בית המשפט העליון",
    'ביהמ"ש המחוזי': "בית המשפט המחוזי",
    'ביהמ"ש לעניינים מנהליים': "בית המשפט לעניינים מנהליים",
    'ביה"ד הארצי': "בית הדין הארצי לעבודה",
    'ביה"ד האזורי': "בית הדין האזורי לעבודה",

    # People & Roles
    'עו"ד': "עורך דין",
    'עוה"ד': "עורך הדין",
    'ב"כ': "בא כוח",
    'פרקל"ט': "פרקליט",
    'מ"מ': "ממלא מקום",
    'סגן נש"מ': "סגן נשיא",
    'נש"מ': "נשיא",
    'ד"ר': "דוקטור",
    'פרופ\'': "פרופסור",
    'עד"מ': "על דעת מומחה",

    # Case types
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
    'הפ"ב': "המרצת פתיחה בבית משפט",
    'בש"א': "בקשה בהליך אזרחי",
    'בש"פ': "בקשה בהליך פלילי",
    'ת"ת': "תביעה בתיק תעבורה",
    'עת"מ': "עתירה מנהלית",
    'ע"ע': "ערעור עבודה",
    'ד"מ': "דיון מהיר",
    'ס"ח': "ספר החוקים",
    'ק"ת': "קובץ התקנות",
    'י"פ': "ילקוט פרסומים",
    'תנ"ד': "תביעה נגד דייר",
    'תט"ב': "תובענה ייצוגית",

    # Legal terms
    'מ"ע': "מעשה עשה",
    'מ"א': "מעשה אי עשיה",
    'פ"ד': "פסקי דין",
    'תק"ם': "תקליטור משפטי",
    'תק"ע': "תקליטור עליון",
    'נ"ט': "נספח טיפולי",
    'נ"ב': "נוסח בלתי",
    'מ"ח': "מספר חוק",
    'סעי"ק': "סעיף קטן",
    'ס"ק': "סעיף קטן",
    'חוה"ד': "חוות דעת",
    # Note: 'מ"מ' already defined above in Titles section

    # Common
    'ו/או': "ו/או",
    'וכו\'': "וכולי",
    'וכד\'': "וכדומה",
    'ר\'': "ראה",
    'השו\'': "השווה",
    'כב\'': "כבוד",
    'מס\'': "מספר",
    'עמ\'': "עמוד",
    'פס\'': "פסקה",
    'תשל"ז': "תשל\"ז",
    'לעיל': "לעיל",
    'להלן': "להלן",
    'דלעיל': "דלעיל",
    'דלהלן': "דלהלן",
    'א"כ': "אם כן",
    'כ"א': "כל אחד",
    'כ"ב': "כבוד",
    'הנ"ל': "הנזכר לעיל",
    'הנ"ד': "הנידון",
    'דהיינו': "דהיינו",
    'כגון': "כגון",
    'כדלקמן': "כדלקמן",
    'לפי"כ': "לפיכך",
    'עפ"י': "על פי",
    'ע"י': "על ידי",
    'ע"ש': "על שם",
    'ע"ב': "עמוד ב",
    'כ"כ': "כמו כן",
    'כ"ע': "כל עוד",
    'י"ש': "יש",
    'מ"ט': "מדוע / מה טעם",
    'תו"ב': "תוספת בניה",
    'מע"מ': "מס ערך מוסף",
    'ני"ע': "ניירות ערך",
}


# ===================================================================
#  NIKUD & UNICODE
# ===================================================================

# Hebrew nikud (vowel marks) Unicode range
_NIKUD_PATTERN = re.compile(r"[\u0591-\u05C7]")

# Hebrew letter range
_HEBREW_LETTER = re.compile(r"[\u05D0-\u05EA]")

# Maqaf (Hebrew hyphen)
_MAQAF = "\u05BE"


# ===================================================================
#  REVERSED HEBREW DETECTION & FIX
#  pdfplumber sometimes extracts Hebrew PDFs with each word's
#  characters reversed (RTL layout read as LTR).  For example:
#     "בית המשפט"  →  "תיב טפשמה"
#  Each space-separated token has its characters individually reversed.
# ===================================================================

# Common Hebrew legal words in their REVERSED form (non-words)
_REVERSED_MARKERS = [
    "טפשמ",     # משפט  (justice/court)
    "טפושה",    # השופט (the judge)
    "ןיד",      # דין   (law)
    "עבות",     # תובע  (plaintiff)
    "עבתנ",     # נתבע  (defendant)
    "ףיעס",     # סעיף  (section)
    "קוח",      # חוק   (law/statute)
    "ררעמ",     # מערער (appellant)
    "בישמ",     # משיב  (respondent)
    "הטלחה",    # החלטה (decision)
    "רוערע",    # ערעור (appeal)
    "לוקוטורפ", # פרוטוקול (protocol)
    "ריהצת",    # תצהיר (affidavit)
    "תעד",      # דעת   (opinion)
    "דובכ",     # כבוד  (honor)
    "ינפל",     # לפני  (before)
]

# Same words in their CORRECT form
_NORMAL_MARKERS = [
    "משפט", "השופט", "דין", "תובע", "נתבע", "סעיף", "חוק",
    "מערער", "משיב", "החלטה", "ערעור", "פרוטוקול", "תצהיר",
    "דעת", "כבוד", "לפני",
]


def _is_hebrew_reversed(text: str) -> bool:
    """
    Detect if Hebrew text has per-word character reversal.

    This is a common pdfplumber artifact on RTL Hebrew PDFs where
    each word's characters are individually reversed.
    """
    sample = text[:8000]
    rev_count = sum(1 for m in _REVERSED_MARKERS if m in sample)
    norm_count = sum(1 for m in _NORMAL_MARKERS if m in sample)
    # Reversed if we find ≥2 reversed markers AND more reversed than normal
    return rev_count >= 2 and rev_count > norm_count


def fix_reversed_hebrew(text: str) -> str:
    """
    Fix per-word character reversal from pdfplumber Hebrew extraction.

    Each space-separated token that contains Hebrew characters has
    its characters reversed back to correct order.
    Non-Hebrew tokens (numbers, Latin, pure punctuation) are left as-is.
    """
    if not text or not _is_hebrew_reversed(text):
        return text

    logger.info("  ⚠ Detected reversed Hebrew text – applying per-word character fix")

    lines = text.split('\n')
    fixed_lines = []
    for line in lines:
        if not line.strip():
            fixed_lines.append(line)
            continue
        words = line.split(' ')
        fixed_words = []
        for word in words:
            if not word:
                fixed_words.append(word)
            elif _HEBREW_LETTER.search(word):
                fixed_words.append(word[::-1])
            else:
                fixed_words.append(word)
        fixed_lines.append(' '.join(fixed_words))
    return '\n'.join(fixed_lines)


def remove_nikud(text: str) -> str:
    """Remove Hebrew vowel marks (nikud/niqqud) from text."""
    return _NIKUD_PATTERN.sub("", text)


def is_hebrew(text: str) -> bool:
    """Check if text contains significant Hebrew content."""
    if not text:
        return False
    hebrew_chars = len(_HEBREW_LETTER.findall(text))
    total_alpha = sum(1 for c in text if c.isalpha())
    if total_alpha == 0:
        return False
    return (hebrew_chars / total_alpha) > 0.3


# ===================================================================
#  TEXT NORMALIZATION
# ===================================================================

def normalize_whitespace(text: str) -> str:
    """Normalize whitespace: collapse multiple spaces, fix line endings."""
    # Normalize unicode
    text = unicodedata.normalize("NFC", text)
    # Replace various unicode spaces with regular space
    text = re.sub(r"[\u00A0\u2000-\u200B\u202F\u205F\u3000]", " ", text)
    # Collapse multiple spaces
    text = re.sub(r" {2,}", " ", text)
    # Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse multiple blank lines into max 2
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def fix_rtl_artifacts(text: str) -> str:
    """Remove RTL/LTR unicode control characters that mess up processing."""
    # Remove directional marks
    controls = [
        "\u200E",  # LRM
        "\u200F",  # RLM
        "\u200B",  # ZWSP
        "\u200C",  # ZWNJ
        "\u200D",  # ZWJ
        "\u202A",  # LRE
        "\u202B",  # RLE
        "\u202C",  # PDF
        "\u202D",  # LRO
        "\u202E",  # RLO
        "\u2066",  # LRI
        "\u2067",  # RLI
        "\u2068",  # FSI
        "\u2069",  # PDI
        "\uFEFF",  # BOM
    ]
    for c in controls:
        text = text.replace(c, "")
    return text


def expand_abbreviations(text: str) -> str:
    """Expand known Hebrew legal abbreviations."""
    # Sort by length (longest first) to avoid partial replacements
    sorted_abbrevs = sorted(LEGAL_ABBREVIATIONS.keys(), key=len, reverse=True)
    for abbrev in sorted_abbrevs:
        if abbrev in text:
            text = text.replace(abbrev, LEGAL_ABBREVIATIONS[abbrev])
    return text


def normalize_legal_text(text: str) -> str:
    """
    Full normalization pipeline for Hebrew legal text.

    Order matters:
      1. Fix reversed Hebrew (pdfplumber RTL artifact — per-word char reversal)
      2. Fix RTL Unicode control characters
      3. Remove nikud
      4. Normalize whitespace
      5. (Do NOT expand abbreviations by default – preserves original for citation parsing)
    """
    text = fix_reversed_hebrew(text)   # Must be FIRST – fixes garbled text
    text = fix_rtl_artifacts(text)
    text = remove_nikud(text)
    text = normalize_whitespace(text)
    return text


# ===================================================================
#  TEXT QUALITY ASSESSMENT
# ===================================================================

def assess_text_quality(text: str) -> dict:
    """
    Assess the quality of extracted text to decide processing strategy.

    Returns dict with:
      - is_hebrew: bool
      - hebrew_ratio: float (0-1)
      - avg_word_length: float
      - has_legal_structure: bool (numbered sections, etc.)
      - garbled_ratio: float (0-1, high = OCR issues)
      - quality_score: float (0-1, overall)
    """
    if not text or len(text) < 10:
        return {
            "is_hebrew": False, "hebrew_ratio": 0, "avg_word_length": 0,
            "has_legal_structure": False, "garbled_ratio": 1.0, "quality_score": 0,
        }

    words = text.split()
    total_chars = len(text)
    hebrew_chars = len(_HEBREW_LETTER.findall(text))
    alpha_chars = sum(1 for c in text if c.isalpha())
    hebrew_ratio = hebrew_chars / max(alpha_chars, 1)

    # Average word length (Hebrew words are typically 3-8 chars)
    avg_word = sum(len(w) for w in words) / max(len(words), 1)

    # Legal structure markers
    structure_patterns = [
        r"סעיף\s+\d+",          # סעיף 3
        r"\d+\.",                 # 1. 2. 3.
        r"[א-ת]\.",             # א. ב. ג.
        r"פסק[- ]דין",          # פסק דין
        r"ניתן.{0,20}היום",      # ניתן היום
        r"בפני.{0,10}(שופט|דיין)", # בפני שופט
    ]
    has_structure = any(re.search(p, text) for p in structure_patterns)

    # Garbled text detection (unusual char sequences, too many special chars)
    special_chars = sum(1 for c in text if not c.isalnum() and not c.isspace() and c not in '.,;:!?()-"\'')
    garbled_ratio = special_chars / max(total_chars, 1)

    # Overall quality score
    quality = 1.0
    if hebrew_ratio < 0.2 and is_hebrew(text):
        quality -= 0.3
    if avg_word < 2 or avg_word > 15:
        quality -= 0.2
    if garbled_ratio > 0.1:
        quality -= 0.3
    if not has_structure:
        quality -= 0.1
    quality = max(0.0, min(1.0, quality))

    return {
        "is_hebrew": hebrew_ratio > 0.3,
        "hebrew_ratio": round(hebrew_ratio, 3),
        "avg_word_length": round(avg_word, 2),
        "has_legal_structure": has_structure,
        "garbled_ratio": round(garbled_ratio, 3),
        "quality_score": round(quality, 3),
        "char_count": total_chars,
        "word_count": len(words),
    }


# ===================================================================
#  TOKENIZATION
# ===================================================================

def tokenize_hebrew(text: str) -> list[str]:
    """
    Basic Hebrew-aware tokenizer for legal text.
    Preserves compound legal terms and quoted phrases.
    """
    # Normalize first
    text = normalize_legal_text(text)

    # Split on whitespace and punctuation, keeping Hebrew words intact
    tokens = re.findall(r'[\u05D0-\u05EA]+(?:"[\u05D0-\u05EA]+)*|[a-zA-Z]+|\d+', text)
    return tokens


def extract_sentences(text: str) -> list[str]:
    """
    Split Hebrew legal text into sentences.
    Handles Hebrew sentence boundaries (period, colon before numbered list, etc.)
    """
    # Normalize
    text = normalize_legal_text(text)

    # Split on sentence boundaries
    # Hebrew legal docs use: period, semicolon at end of clause,
    # colon before list, and newline before numbered item
    sentences = re.split(r'(?<=[.!?])\s+(?=[^\d])|(?<=:)\s*\n|\n(?=\d+\.|\([א-ת]\))', text)

    # Clean and filter
    sentences = [s.strip() for s in sentences if s.strip() and len(s.strip()) > 5]
    return sentences
