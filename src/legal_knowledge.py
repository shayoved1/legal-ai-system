"""
Israeli Legal Knowledge Base.

Reference data about the Israeli legal system:
  - Court hierarchy and jurisdiction
  - Legal areas (civil, criminal, administrative, labor, family)
  - Common Israeli statutes and their structure
  - Procedural rules and deadlines
  - Legal area classification from terms/keywords
"""
from __future__ import annotations

import re
import logging

logger = logging.getLogger("LegalAgent.Knowledge")


# ===================================================================
#  COURT HIERARCHY
# ===================================================================

COURT_HIERARCHY = {
    "בית המשפט העליון": {
        "level": 1,
        "type": "עליון",
        "jurisdiction": "ערעורים, בג\"ץ, דיון נוסף",
        "sits_in": "ירושלים",
        "case_types": ["ע\"א", "ע\"פ", "בג\"ץ", "דנ\"א", "דנ\"פ", "רע\"א", "רע\"פ"],
    },
    "בית המשפט המחוזי": {
        "level": 2,
        "type": "מחוזי",
        "jurisdiction": "תביעות מעל סכום, ערעורים על שלום, פלילי חמור",
        "districts": ["ירושלים", "תל אביב", "חיפה", "מרכז", "באר שבע", "נצרת"],
        "case_types": ["ת\"א", "ת\"פ", "ע\"א", "ע\"פ", "ה\"פ", "פש\"ר"],
    },
    "בית משפט השלום": {
        "level": 3,
        "type": "שלום",
        "jurisdiction": "תביעות עד סכום, פלילי קל, תעבורה",
        "case_types": ["ת\"א", "ת\"פ", "ת\"ת", "ד\"מ"],
    },
    "בית הדין הארצי לעבודה": {
        "level": 2,
        "type": "עבודה",
        "jurisdiction": "ערעורים על בית הדין האזורי",
        "sits_in": "ירושלים",
        "case_types": ["ע\"ע"],
    },
    "בית הדין האזורי לעבודה": {
        "level": 3,
        "type": "עבודה",
        "jurisdiction": "יחסי עבודה, ביטוח לאומי",
        "districts": ["ירושלים", "תל אביב", "חיפה", "באר שבע", "נצרת"],
        "case_types": ["תב\"ע", "ד\"מ"],
    },
    "בית המשפט לענייני משפחה": {
        "level": 3,
        "type": "משפחה",
        "jurisdiction": "גירושין, משמורת, מזונות, ירושה",
        "case_types": ["תמ\"ש"],
    },
    "בית הדין הרבני": {
        "level": 3,
        "type": "דתי",
        "jurisdiction": "נישואין, גירושין (ליהודים)",
    },
    "בית המשפט לעניינים מנהליים": {
        "level": 2,
        "type": "מנהלי",
        "jurisdiction": "עתירות מנהליות, ערעורים מנהליים",
        "case_types": ["עת\"מ"],
    },
}


# ===================================================================
#  LEGAL AREAS
# ===================================================================

class LegalArea:
    """Classification of legal areas."""

    AREAS = {
        "אזרחי": {
            "name": "משפט אזרחי",
            "keywords": [
                "חוזה", "חוזים", "הסכם", "נזיקין", "רשלנות", "הפרה", "פיצוי",
                "פיצויים", "נזק", "תביעה", "עילה", "שיפוי", "אחריות", "חובת זהירות",
                "גרם הפרה", "עשיית עושר", "פגיעה", "תרופה", "ביטול", "אכיפה",
                "קניין", "מקרקעין", "שכירות", "מכר", "שעבוד", "משכנתא",
                "ירושה", "צוואה", "עיזבון",
            ],
            "statutes": [
                "חוק החוזים", "חוק הנזיקין", "פקודת הנזיקין", "חוק המכר",
                "חוק השכירות", "חוק המקרקעין", "חוק הירושה", "חוק עשיית עושר",
            ],
        },
        "פלילי": {
            "name": "משפט פלילי",
            "keywords": [
                "עבירה", "אשמה", "אישום", "הרשעה", "זיכוי", "עונש", "מאסר",
                "קנס", "מבחן", "ציבורי", "פשע", "עוון", "חטא", "גניבה",
                "רצח", "תקיפה", "הונאה", "מרמה", "סחר", "סמים", "שוד",
                "כתב אישום", "גזר דין", "הסדר טיעון", "שחרור", "ערבות",
                "מעצר", "חקירה", "משטרה", "פרקליטות",
            ],
            "statutes": [
                "חוק העונשין", "פקודת סדר הדין הפלילי", "חוק סדר הדין הפלילי",
                "חוק המעצרים", "פקודת הסמים",
            ],
        },
        "מנהלי": {
            "name": "משפט מנהלי",
            "keywords": [
                "עתירה", "רשות", "מנהלי", "רישיון", "היתר", "תכנון", "בנייה",
                "מכרז", "סבירות", "מידתיות", "שיקול דעת", "ביקורת שיפוטית",
                "רשות מקומית", "עירייה", "ועדה", "ממשלה", "השר", "שר ה", "מדינה",
            ],
            "statutes": [
                "חוק בתי משפט לעניינים מנהליים", "חוק התכנון והבנייה",
                "חוק חופש המידע", "חוק מבקר המדינה",
            ],
        },
        "עבודה": {
            "name": "דיני עבודה",
            "keywords": [
                "עובד", "מעביד", "פיטורין", "פיטורים", "פיצויי פיטורין",
                "שכר", "משכורת", "חופשה", "מחלה", "הבראה", "פנסיה",
                "ביטוח לאומי", "תאונת עבודה", "הסכם קיבוצי", "ארגון עובדים",
                "יחסי עבודה", "זכויות עובדים", "שעות עבודה", "שעות נוספות",
            ],
            "statutes": [
                "חוק פיצויי פיטורים", "חוק שעות עבודה ומנוחה",
                "חוק חופשה שנתית", "חוק הגנת השכר", "חוק עבודת נשים",
                "חוק הסכמים קיבוציים",
            ],
        },
        "משפחה": {
            "name": "דיני משפחה",
            "keywords": [
                "גירושין", "נישואין", "משמורת", "מזונות", "חלוקת רכוש",
                "הסכם ממון", "אפוטרופסות", "ילד", "ילדים", "הורים",
                "אימוץ", "קטין", "בית דין רבני",
            ],
            "statutes": [
                "חוק בית המשפט לענייני משפחה", "חוק יחסי ממון",
                "חוק הכשרות המשפטית", "חוק האימוץ",
            ],
        },
        "חוקתי": {
            "name": "משפט חוקתי",
            "keywords": [
                "חוק יסוד", "זכויות אדם", "כבוד האדם", "חירות", "שוויון",
                "חופש ביטוי", "חופש עיסוק", "קניין", "פרטיות",
                "בג\"ץ", "חוקתיות", "ביקורת חוקתיות", "פסקת הגבלה",
            ],
            "statutes": [
                "חוק יסוד: כבוד האדם וחירותו",
                "חוק יסוד: חופש העיסוק",
                "חוק יסוד: השפיטה",
                "חוק יסוד: הכנסת",
            ],
        },
        "מסחרי": {
            "name": "משפט מסחרי",
            "keywords": [
                "חברה", "חברות", "דירקטוריון", "בעלי מניות", "מניה",
                "ניירות ערך", "בורסה", "פירוק", "חדלות פירעון", "כינוס נכסים",
                "סימן מסחרי", "פטנט", "קניין רוחני", "זכויות יוצרים",
                "תחרות", "הגבלים עסקיים", "מונופול",
            ],
            "statutes": [
                "חוק החברות", "פקודת החברות", "חוק ניירות ערך",
                "חוק ההגבלים העסקיים", "פקודת פשיטת הרגל",
                "חוק חדלות פירעון ושיקום כלכלי",
            ],
        },
    }

    @classmethod
    def classify(cls, text: str) -> list[dict]:
        """
        Classify a document's legal areas based on keyword presence.

        Returns sorted list of dicts with area name and confidence score.
        Uses Hebrew word-boundary matching for short keywords to avoid
        false positives (e.g. 'שר' matching inside 'משרד').
        """
        scores = []

        for area_key, area_data in cls.AREAS.items():
            score = 0
            matched_keywords = []

            for kw in area_data["keywords"]:
                if len(kw) <= 2:
                    # Very short keywords need Hebrew word boundaries
                    pattern = r'(?<![א-ת])' + re.escape(kw) + r'(?![א-ת])'
                    count = len(re.findall(pattern, text))
                else:
                    count = text.count(kw)
                if count > 0:
                    score += count
                    matched_keywords.append(kw)

            for statute in area_data.get("statutes", []):
                if statute in text:
                    score += 5  # Statute mentions are strong signals
                    matched_keywords.append(statute)

            if score > 0:
                scores.append({
                    "area": area_key,
                    "name": area_data["name"],
                    "score": score,
                    "matched_keywords": matched_keywords[:10],  # Top 10
                    "confidence": min(score / 20.0, 1.0),
                })

        scores.sort(key=lambda x: x["score"], reverse=True)
        return scores

    @classmethod
    def get_primary_area(cls, text: str) -> str:
        """Get the primary legal area of a document."""
        areas = cls.classify(text)
        return areas[0]["area"] if areas else "כללי"


# ===================================================================
#  PROCEDURAL RULES & DEADLINES
# ===================================================================

PROCEDURAL_DEADLINES = {
    "ערעור_אזרחי": {
        "deadline": "45 ימים",
        "from": "מיום מתן פסק הדין",
        "court": "בית המשפט המחוזי / העליון",
        "basis": "תקנות סדר הדין האזרחי, התשע\"ט-2018",
    },
    "ערעור_פלילי": {
        "deadline": "45 ימים",
        "from": "מיום מתן גזר הדין",
        "court": "בית המשפט המחוזי / העליון",
        "basis": "חוק סדר הדין הפלילי",
    },
    "רשות_ערעור": {
        "deadline": "30 ימים",
        "from": "מיום מתן ההחלטה",
        "court": "בית המשפט שמעל",
        "basis": "תקנות סדר הדין האזרחי",
    },
    "דיון_נוסף": {
        "deadline": "30 ימים",
        "from": "מיום מתן פסק הדין של העליון",
        "court": "בית המשפט העליון",
        "basis": "חוק בתי המשפט",
    },
    "עתירה_בגץ": {
        "deadline": "ללא מגבלה קשיחה",
        "from": "שיהוי מהותי עלול להוביל לדחייה",
        "court": "בית המשפט העליון",
        "basis": "חוק בתי המשפט",
    },
    "הגשת_כתב_הגנה": {
        "deadline": "60 ימים",
        "from": "מיום המצאת כתב התביעה",
        "basis": "תקנות סדר הדין האזרחי, התשע\"ט-2018",
    },
    "התיישנות_אזרחי": {
        "deadline": "7 שנים",
        "from": "מיום שנולדה העילה",
        "basis": "חוק ההתיישנות, התשי\"ח-1958",
    },
    "התיישנות_מקרקעין": {
        "deadline": "15 שנים (25 שנים ללא רישום)",
        "from": "מיום שנולדה העילה",
        "basis": "חוק ההתיישנות",
    },
    "התיישנות_פלילי": {
        "deadline": "משתנה לפי חומרת העבירה",
        "from": "מיום ביצוע העבירה",
        "basis": "חוק סדר הדין הפלילי",
    },
}


# ===================================================================
#  KEY ISRAELI STATUTES
# ===================================================================

KEY_STATUTES = {
    "חוקי יסוד": [
        "חוק יסוד: הכנסת (1958)",
        "חוק יסוד: מקרקעי ישראל (1960)",
        "חוק יסוד: נשיא המדינה (1964)",
        "חוק יסוד: הממשלה (2001)",
        "חוק יסוד: משק המדינה (1975)",
        "חוק יסוד: הצבא (1976)",
        "חוק יסוד: ירושלים בירת ישראל (1980)",
        "חוק יסוד: השפיטה (1984)",
        "חוק יסוד: מבקר המדינה (1988)",
        "חוק יסוד: כבוד האדם וחירותו (1992)",
        "חוק יסוד: חופש העיסוק (1994)",
        "חוק יסוד: משאל עם (2014)",
        "חוק יסוד: הלאום (2018)",
    ],
    "חקיקה אזרחית": [
        "חוק החוזים (חלק כללי), התשל\"ג-1973",
        "חוק החוזים (תרופות בשל הפרת חוזה), התשל\"א-1970",
        "פקודת הנזיקין [נוסח חדש]",
        "חוק המכר, התשכ\"ח-1968",
        "חוק המקרקעין, התשכ\"ט-1969",
        "חוק השכירות והשאילה, התשל\"א-1971",
        "חוק עשיית עושר ולא במשפט, התשל\"ט-1979",
        "חוק הירושה, התשכ\"ה-1965",
    ],
    "חקיקה פלילית": [
        "חוק העונשין, התשל\"ז-1977",
        "חוק סדר הדין הפלילי [נוסח משולב], התשמ\"ב-1982",
        "חוק המעצרים (סמכויות אכיפה), התשנ\"ו-1996",
    ],
    "חקיקת עבודה": [
        "חוק פיצויי פיטורים, התשכ\"ג-1963",
        "חוק שעות עבודה ומנוחה, התשי\"א-1951",
        "חוק חופשה שנתית, התשי\"א-1951",
        "חוק הגנת השכר, התשי\"ח-1958",
        "חוק עבודת נשים, התשי\"ד-1954",
        "חוק הסכמים קיבוציים, התשי\"ז-1957",
    ],
}


def get_court_info(court_name: str) -> dict | None:
    """Get information about a court by name (fuzzy match)."""
    for name, info in COURT_HIERARCHY.items():
        if court_name in name or name in court_name:
            return {"name": name, **info}
    return None


def get_deadline_info(action: str) -> dict | None:
    """Get procedural deadline information for a legal action."""
    for key, info in PROCEDURAL_DEADLINES.items():
        if action in key or key.replace("_", " ") in action:
            return info
    return None


def calculate_deadline(action_key: str, from_date_str: str) -> dict | None:
    """
    Calculate an actual deadline date from an action type and start date.

    Args:
        action_key: Key from PROCEDURAL_DEADLINES (e.g. "ערעור_אזרחי")
        from_date_str: Date string in format DD/MM/YYYY or YYYY-MM-DD

    Returns:
        Dict with deadline_date, days_remaining, etc.
    """
    from datetime import datetime, timedelta
    import re

    info = PROCEDURAL_DEADLINES.get(action_key)
    if not info:
        return None

    # Parse date
    from_date = None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y", "%d-%m-%Y"):
        try:
            from_date = datetime.strptime(from_date_str.strip(), fmt)
            break
        except ValueError:
            continue
    if not from_date:
        return None

    # Extract days from deadline string
    deadline_str = info["deadline"]
    days_match = re.search(r"(\d+)\s*(?:ימים|יום)", deadline_str)
    years_match = re.search(r"(\d+)\s*שנ", deadline_str)

    if days_match:
        delta_days = int(days_match.group(1))
        deadline_date = from_date + timedelta(days=delta_days)
    elif years_match:
        delta_years = int(years_match.group(1))
        try:
            deadline_date = from_date.replace(year=from_date.year + delta_years)
        except ValueError:
            # Feb 29 in a leap year -> target year is not leap
            deadline_date = from_date.replace(
                year=from_date.year + delta_years, month=3, day=1
            )
    else:
        return {
            "action": action_key.replace("_", " "),
            "from_date": from_date.strftime("%d/%m/%Y"),
            "deadline": deadline_str,
            "note": info.get("from", ""),
            "basis": info.get("basis", ""),
            "calculable": False,
        }

    days_remaining = (deadline_date - datetime.now()).days

    return {
        "action": action_key.replace("_", " "),
        "from_date": from_date.strftime("%d/%m/%Y"),
        "deadline_date": deadline_date.strftime("%d/%m/%Y"),
        "days_total": (deadline_date - from_date).days,
        "days_remaining": days_remaining,
        "is_expired": days_remaining < 0,
        "is_urgent": 0 <= days_remaining <= 14,
        "deadline_rule": deadline_str,
        "note": info.get("from", ""),
        "basis": info.get("basis", ""),
        "calculable": True,
    }


def classify_legal_areas(text: str) -> list[dict]:
    """Classify the legal areas of a document."""
    return LegalArea.classify(text)
