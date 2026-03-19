"""
Timeline Extractor for Israeli Legal Documents.

Extracts dates, events, and deadlines from legal text and builds
a structured chronological timeline for case analysis.
"""
from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

logger = logging.getLogger("LegalAgent.Timeline")

# ===================================================================
#  DATE PATTERNS
# ===================================================================

# Hebrew month names → month number
HEBREW_MONTHS = {
    "ינואר": 1, "פברואר": 2, "מרץ": 3, "מרס": 3,
    "אפריל": 4, "מאי": 5, "יוני": 6, "יולי": 7,
    "אוגוסט": 8, "ספטמבר": 9, "אוקטובר": 10,
    "נובמבר": 11, "דצמבר": 12,
}

MONTH_PATTERN = "|".join(HEBREW_MONTHS.keys())

# dd.mm.yyyy or dd/mm/yyyy or dd-mm-yyyy
DATE_NUMERIC_RE = re.compile(
    r"\b(\d{1,2})[./\-](\d{1,2})[./\-]((?:19|20)\d{2})\b"
)

# "ביום 15 לינואר 2024" / "ביום 15.1.2024"
DATE_HEBREW_RE = re.compile(
    rf"\b(\d{{1,2}})\s+(?:ל|ב)?({MONTH_PATTERN})\s+((?:19|20)\d{{2}})\b"
)

# "ביום 15/01/2024" with optional prefix
DATE_PREFIX_RE = re.compile(
    r"(?:ביום|בתאריך|מיום|מתאריך|עד\s+(?:ליום|לתאריך)|ב-|ב)\s*"
    r"(\d{1,2})[./\-](\d{1,2})[./\-]((?:19|20)\d{2})"
)


# ===================================================================
#  EVENT CATEGORY KEYWORDS
# ===================================================================

EVENT_CATEGORIES = {
    "הגשה": [
        "הוגש", "הוגשה", "הגיש", "הגישה", "הגשת", "נמסר", "נמסרה", "הומצא",
    ],
    "החלטה": [
        "החליט", "החליטה", "נקבע", "נפסק", "ניתנה החלטה", "החלטה",
        "הוחלט", "ניתן פסק", "גזר דין", "הכרעת דין",
    ],
    "דיון": [
        "דיון", "ישיבה", "שמיעת", "הוקדש דיון", "התקיימה ישיבה",
        "דיון הוכחות", "קדם משפט",
    ],
    "התקשרות": [
        "נחתם", "נחתמה", "נכרת", "נכרתה", "הסכם", "חוזה",
        "התקשרות", "חתימה",
    ],
    "הפרה": [
        "הפר", "הפרה", "הופר", "הפרת", "ביטול", "בוטל", "בוטלה",
    ],
    "אירוע": [
        "התרחש", "התרחשה", "אירע", "נעשה", "בוצע", "בוצעה",
        "נפטר", "נפגע", "נפגעה", "נהרג", "נעצר",
    ],
    "מועד": [
        "מועד", "תאריך יעד", "דדליין", "מועד אחרון", "עד ליום",
    ],
    "תשלום": [
        "שולם", "שולמה", "תשלום", "שילם", "שילמה", "חוב", "סכום",
    ],
}


# ===================================================================
#  DATA CLASSES
# ===================================================================

@dataclass
class TimelineEvent:
    """A single event in a legal timeline."""
    date: Optional[date]
    date_text: str  # Original text of the date
    description: str  # Surrounding context
    category: str  # Event category (הגשה, החלטה, etc.)
    position: int  # Character position in text
    confidence: float  # 0-1 confidence score

    def to_dict(self) -> dict:
        return {
            "date": self.date.isoformat() if self.date else None,
            "date_text": self.date_text,
            "description": self.description,
            "category": self.category,
            "position": self.position,
            "confidence": self.confidence,
        }


@dataclass
class Timeline:
    """A complete timeline of events extracted from a document."""
    events: list[TimelineEvent] = field(default_factory=list)
    source_file: str = ""
    total_dates_found: int = 0

    @property
    def sorted_events(self) -> list[TimelineEvent]:
        """Events sorted chronologically (unknown dates at end)."""
        dated = [e for e in self.events if e.date]
        undated = [e for e in self.events if not e.date]
        dated.sort(key=lambda e: e.date)
        return dated + undated

    @property
    def date_range(self) -> tuple[Optional[date], Optional[date]]:
        """Get earliest and latest dates."""
        dates = [e.date for e in self.events if e.date]
        if not dates:
            return None, None
        return min(dates), max(dates)

    def to_dict(self) -> dict:
        earliest, latest = self.date_range
        return {
            "source_file": self.source_file,
            "total_events": len(self.events),
            "total_dates_found": self.total_dates_found,
            "date_range": {
                "earliest": earliest.isoformat() if earliest else None,
                "latest": latest.isoformat() if latest else None,
            },
            "events": [e.to_dict() for e in self.sorted_events],
        }


# ===================================================================
#  EXTRACTION LOGIC
# ===================================================================

def _parse_numeric_date(day: str, month: str, year: str) -> Optional[date]:
    """Safely parse a numeric date."""
    try:
        d, m, y = int(day), int(month), int(year)
        if 1 <= d <= 31 and 1 <= m <= 12 and 1900 <= y <= 2100:
            return date(y, m, d)
    except (ValueError, OverflowError):
        pass
    return None


def _parse_hebrew_date(day: str, month_name: str, year: str) -> Optional[date]:
    """Parse a date with Hebrew month name."""
    m = HEBREW_MONTHS.get(month_name)
    if m is None:
        return None
    return _parse_numeric_date(day, str(m), year)


def _extract_context(text: str, start: int, end: int, window: int = 120) -> str:
    """Extract context around a date mention."""
    ctx_start = max(0, start - window)
    ctx_end = min(len(text), end + window)

    snippet = text[ctx_start:ctx_end].strip()
    # Clean up whitespace
    snippet = re.sub(r"\s+", " ", snippet)

    # Try to cut at sentence boundaries
    if ctx_start > 0:
        first_period = snippet.find(".")
        if 0 < first_period < 40:
            snippet = snippet[first_period + 1:].strip()

    if ctx_end < len(text):
        last_period = snippet.rfind(".")
        if last_period > len(snippet) - 40:
            snippet = snippet[:last_period + 1].strip()

    return snippet


def _classify_event(context: str) -> tuple[str, float]:
    """Classify an event based on its context text."""
    best_category = "כללי"
    best_score = 0.0

    for category, keywords in EVENT_CATEGORIES.items():
        score = sum(1 for kw in keywords if kw in context)
        if score > best_score:
            best_score = score
            best_category = category

    confidence = min(best_score / 3.0, 1.0) if best_score > 0 else 0.3
    return best_category, confidence


def extract_dates(text: str) -> list[dict]:
    """
    Extract all date mentions from text.

    Returns list of dicts with:
      - date: parsed date object or None
      - date_text: original text of the date
      - position: character position in text
    """
    found = []

    # Pattern 1: Numeric dates (dd/mm/yyyy)
    for m in DATE_NUMERIC_RE.finditer(text):
        parsed = _parse_numeric_date(m.group(1), m.group(2), m.group(3))
        found.append({
            "date": parsed,
            "date_text": m.group(0),
            "position": m.start(),
        })

    # Pattern 2: Hebrew month names
    for m in DATE_HEBREW_RE.finditer(text):
        parsed = _parse_hebrew_date(m.group(1), m.group(2), m.group(3))
        found.append({
            "date": parsed,
            "date_text": m.group(0),
            "position": m.start(),
        })

    # Pattern 3: Prefixed dates (ביום, בתאריך, etc.)
    for m in DATE_PREFIX_RE.finditer(text):
        parsed = _parse_numeric_date(m.group(1), m.group(2), m.group(3))
        # Only add if not already captured by numeric pattern at same position
        if not any(abs(f["position"] - m.start()) < 10 for f in found):
            found.append({
                "date": parsed,
                "date_text": m.group(0),
                "position": m.start(),
            })

    # Deduplicate by position (within 5 chars)
    deduped = []
    for item in sorted(found, key=lambda x: x["position"]):
        if not deduped or abs(item["position"] - deduped[-1]["position"]) > 5:
            deduped.append(item)

    return deduped


def build_timeline(text: str, source_file: str = "") -> Timeline:
    """
    Build a complete timeline from a legal document.

    Steps:
      1. Extract all date mentions
      2. Extract context around each date
      3. Classify events by category
      4. Build sorted timeline
    """
    dates = extract_dates(text)

    timeline = Timeline(source_file=source_file, total_dates_found=len(dates))

    for d in dates:
        context = _extract_context(text, d["position"], d["position"] + len(d["date_text"]))
        category, confidence = _classify_event(context)

        event = TimelineEvent(
            date=d["date"],
            date_text=d["date_text"],
            description=context,
            category=category,
            position=d["position"],
            confidence=confidence,
        )
        timeline.events.append(event)

    logger.info(
        "Timeline built: %d events from %d dates in '%s'",
        len(timeline.events), timeline.total_dates_found, source_file
    )
    return timeline


def extract_deadlines(text: str) -> list[dict]:
    """
    Extract legal deadlines mentioned in text.

    Looks for patterns like:
      - "תוך X ימים" / "תוך X חודשים"
      - "עד ליום ..."
      - "לא יאוחר מ..."
      - "בתוך X ימי עבודה"
    """
    deadlines = []

    deadline_patterns = [
        (r"תוך\s+(\d+)\s+(ימים|ימי עבודה|חודשים|שבועות|שנים)", "תוך"),
        (r"עד\s+(?:ליום|לתאריך)\s+(\d{1,2}[./\-]\d{1,2}[./\-](?:19|20)\d{2})", "עד"),
        (r"לא\s+יאוחר\s+מ[--]?\s*(\d{1,2}[./\-]\d{1,2}[./\-](?:19|20)\d{2})", "לא יאוחר מ"),
        (r"בתוך\s+(\d+)\s+(ימים|ימי עבודה|חודשים|שבועות)", "בתוך"),
    ]

    for pattern, deadline_type in deadline_patterns:
        for m in re.finditer(pattern, text):
            context = _extract_context(text, m.start(), m.end(), window=80)
            deadlines.append({
                "type": deadline_type,
                "text": m.group(0),
                "context": context,
                "position": m.start(),
            })

    return deadlines
