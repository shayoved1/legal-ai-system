"""
Generate a realistic Hebrew court ruling PDF for testing the LegalAgent system.
Uses reportlab for proper Hebrew/Unicode support.
"""
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_RIGHT, TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.units import cm
import os

# Output path
OUTPUT = Path(__file__).resolve().parent.parent / "pdfs" / "ruling_sample.pdf"
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

# Try to register a Hebrew-capable font
FONT_NAME = "Helvetica"  # fallback
for font_path in [
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\david.ttf",
    r"C:\Windows\Fonts\tahoma.ttf",
]:
    if os.path.exists(font_path):
        try:
            fname = Path(font_path).stem.capitalize()
            pdfmetrics.registerFont(TTFont(fname, font_path))
            FONT_NAME = fname
            break
        except Exception:
            continue

# The court ruling text
RULING_TEXT = """
בית המשפט המחוזי בתל אביב-יפו

ת"א 45678/23

בפני: כבוד השופטת רחל כהן

התובעת: חברת אלפא טכנולוגיות בע"מ
ע"י ב"כ עו"ד משה לוי

נגד

הנתבעת: חברת בטא פתרונות בע"מ
ע"י ב"כ עו"ד שרה ישראלי

פסק דין

1. מבוא

ביום 15/03/2023 הוגשה תביעה זו על ידי חברת אלפא טכנולוגיות בע"מ (להלן: "התובעת") כנגד חברת בטא פתרונות בע"מ (להלן: "הנתבעת") בעילה של הפרת חוזה ותביעת פיצויים בסך 2,500,000 ש"ח.

התביעה עוסקת בהפרה נטענת של הסכם פיתוח תוכנה שנחתם בין הצדדים ביום 01/06/2022, לפיו התחייבה הנתבעת לפתח מערכת ניהול לקוחות (CRM) עבור התובעת.

2. רקע עובדתי

ביום 01/06/2022 נחתם בין הצדדים הסכם (להלן: "ההסכם") לפיתוח מערכת CRM מותאמת אישית. על פי ההסכם, התחייבה הנתבעת לספק את המערכת המוגמרת עד ליום 01/12/2022, תמורת סך של 500,000 ש"ח.

התובעת שילמה מקדמה בסך 250,000 ש"ח ביום 15/06/2022. על פי סעיף 5 לחוזה, המועד הסופי לאספקה נקבע ל-01/12/2022, כאשר סעיף 8 קובע פיצוי מוסכם בסך 10,000 ש"ח לכל שבוע איחור.

ביום 30/11/2022 הודיעה הנתבעת כי המערכת אינה מוכנה ובקשה ארכה של חודשיים. התובעת הסכימה לארכה עד 01/02/2023, בתנאי שלא ייפגעו זכויותיה לפי ההסכם.

ביום 15/02/2023, לאחר שהמערכת סופקה באיחור וחלקית, ביצעה התובעת בדיקות קבלה. הבדיקות חשפו כי 40% מהפונקציות המבוקשות לא יושמו כלל, וכי המערכת סובלת מתקלות חוזרות.

ביום 01/03/2023 שלחה התובעת מכתב ביטול ההסכם מחמת הפרה יסודית, בהתאם לסעיף 7(א) לחוק החוזים (תרופות בשל הפרת חוזה), התשל"א-1970.

3. טענות הצדדים

טענות התובעת:
א. הנתבעת הפרה את ההסכם הפרה יסודית בכך שלא סיפקה מערכת תקינה במועד.
ב. התובעת זכאית להשבת המקדמה בסך 250,000 ש"ח.
ג. התובעת זכאית לפיצוי מוסכם בגין 10 שבועות איחור – 100,000 ש"ח.
ד. התובעת זכאית לפיצויים בגין נזק תוצאתי – אובדן לקוחות בשווי 2,150,000 ש"ח.
ה. ע"א 817/79 קוסוי נ' בנק י.ל. פויכטוונגר – חובת תום הלב מחייבת ביצוע מלא של ההתחייבויות החוזיות.

טענות הנתבעת:
א. האיחור נגרם בשל שינויים תכופים בדרישות מצד התובעת, בניגוד לסעיף 12 להסכם.
ב. התובעת לא פעלה להקטנת הנזק כנדרש בסעיף 14 לחוק החוזים (תרופות).
ג. הפיצוי הנתבע מופרז ואינו עומד ביחס סביר לנזק.
ד. רע"א 4740/97 כהן נ' לוי – פיצויים תוצאתיים מחייבים הוכחה מדויקת.

4. דיון והכרעה

לאחר שמיעת העדויות ועיון בראיות, להלן הכרעתי:

סעיף 7(א) לחוק החוזים (תרופות בשל הפרת חוזה), התשל"א-1970 קובע כי "נפגע זכאי לבטל את החוזה אם הפרת החוזה היתה יסודית". הוכח כדבעי כי הנתבעת לא עמדה בלוח הזמנים המוסכם, והמערכת שסופקה לא עמדה בדרישות המפרט.

בהתאם להלכת בג"ץ 1/81 שירותי תחבורה ציבוריים באר שבע נ' בית הדין הארצי לעבודה, נקבע כי חובת תום הלב חלה על שני הצדדים לחוזה.

אני מקבלת את טענת התובעת כי הנתבעת הפרה את ההסכם הפרה יסודית. ההסכם בוטל כדין.

באשר לפיצויים:
- השבת המקדמה: 250,000 ש"ח – מתקבל.
- פיצוי מוסכם: 100,000 ש"ח – מתקבל בהתאם לסעיף 15 לחוק החוזים (תרופות).
- נזק תוצאתי: מתוך 2,150,000 ש"ח הנתבעים, אני פוסקת 750,000 ש"ח. התובעת הוכיחה חלקית אובדן לקוחות, אך לא הוכח קשר סיבתי מלא.

5. סיכום

לאור כל האמור, הנתבעת תשלם לתובעת סך כולל של 1,100,000 ש"ח, בתוספת הוצאות משפט ושכ"ט עו"ד בסך 80,000 ש"ח.

הסכום ישולם בתוך 30 יום ממתן פסק דין זה, שאם לא כן ישא הפרשי הצמדה וריבית כחוק.

ניתן להגיש ערעור לבית המשפט העליון בתוך 45 יום ממועד פסק הדין.

ניתן היום, ט"ו בניסן, התשפ"ד (15 באפריל 2024).

___________________
כבוד השופטת רחל כהן
בית המשפט המחוזי בתל אביב-יפו
"""

def create_pdf():
    doc = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    styles = {
        "body": ParagraphStyle(
            "Body",
            fontName=FONT_NAME,
            fontSize=11,
            leading=16,
            alignment=TA_RIGHT,
            wordWrap="RTL",
        ),
        "heading": ParagraphStyle(
            "Heading",
            fontName=FONT_NAME,
            fontSize=14,
            leading=20,
            alignment=TA_CENTER,
            spaceAfter=12,
            spaceBefore=12,
        ),
    }

    story = []
    for line in RULING_TEXT.strip().split("\n"):
        line = line.strip()
        if not line:
            story.append(Spacer(1, 8))
            continue

        # Use heading style for short title-like lines
        if len(line) < 60 and any(line.startswith(w) for w in ["בית המשפט", "פסק דין", "ת\"א", "בפני"]):
            story.append(Paragraph(line, styles["heading"]))
        else:
            story.append(Paragraph(line, styles["body"]))

    doc.build(story)
    print(f"✅ PDF created: {OUTPUT}")
    print(f"   Size: {OUTPUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    create_pdf()
