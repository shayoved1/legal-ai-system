# eval-harness — כלי הערכת איכות תוכן

כלי CLI עצמאי שמריץ prompts מול כמה ספקי LLM (OpenAI, Anthropic, Gemini, Perplexity, וכן ספק Mock ללא מפתח) על תרחישים אמיתיים של תוכן משפטי, תוכן SEO ומענה ראשוני לפניות לקוח, מדרג את הפלט באמצעות rubric אוטומטי (LLM-as-judge) עם אפשרות לציון אנושי, ושומר תוצאות ברות-השוואה וגרסאות.

## מה הכלי עושה ולמה

המטרה: **לבחור prompt ומודל לפי תוצאות מדודות ולא לפי תחושת בטן.** במקום לנחש איזו גרסת prompt עדיפה, מריצים את כל הצירופים (תרחיש × גרסת prompt × מודל), נותנים ציון לכל פלט לפי קריטריונים משוקללים, ומקבלים leaderboard מסודר. כל התרחישים מבוססים על תוכן אמיתי מהאתר הציבורי של המשרד ומנתוני Google Search Console (ללא PII).

הכלי עובד **במלואו גם ללא מפתחות API** בזכות ספק ה-Mock ושופט היוריסטי (`heuristic_mock`) — מה שמאפשר בדיקות, CI והדגמה אופליין. הערכה אמיתית דורשת מפתחות API ומודל שיפוט אמיתי.

## התקנה

```bash
pip install -r requirements.txt
```

## הרצה עם מפתחות API אמיתיים

1. העתיקו את `.env.example` ל-`.env`:
   ```bash
   cp .env.example .env
   ```
2. מלאו את המפתחות הרלוונטיים ב-`.env`:
   ```
   OPENAI_API_KEY=...
   ANTHROPIC_API_KEY=...
   GOOGLE_API_KEY=...
   PERPLEXITY_API_KEY=...
   ```
3. שנו את `default_judge_model` ב-`config/models.yaml` למזהה מודל אמיתי (למשל `openai-gpt4o`), או השתמשו בדגל `--judge`.
4. הריצו, למשל:
   ```bash
   python cli.py run --category legal_content --models openai-gpt4o,anthropic-claude-sonnet --prompt-versions v1,v2 --judge openai-gpt4o
   ```

אם מפתח API חסר או ריק עבור ספק לא-mock, הצירוף נרשם כ-`skipped_no_key` במקום להפיל את כל ההרצה.

## פקודות ה-CLI

```bash
python cli.py list-models                 # רשימת המודלים המוגדרים
python cli.py list-scenarios [--category legal_content]
python cli.py run --category legal_content,seo_content,service_inquiry \
    --models mock --prompt-versions v1,v2 --judge mock
python cli.py report --run-id <run_id>    # מדפיס וכותב leaderboard.md ו-.csv
python cli.py score --run-id <run_id> --scenario lc_01_pirikh_shituf \
    --model mock --prompt-version v1 --human-score 4 --note "הערה"
```

הרצת `run` יוצרת תיקייה `results/<timestamp>_<slug>/` ובה:
- `raw/<scenario_id>__<prompt_version>__<model_id>.json` — הטקסט שנוצר, פלט השופט, וכל המטא-דאטה.
- `summary.csv` — שורה לכל צירוף עם כל הציונים.
- `meta.json` — פרטי ההרצה.

## איך להוסיף מודל חדש

הוסיפו שורה תחת `models:` בקובץ `config/models.yaml`:

```yaml
  - id: openai-gpt4o-mini
    provider: openai            # openai | anthropic | gemini | perplexity | mock
    model: gpt-4o-mini
    api_key_env: OPENAI_API_KEY
    base_url: https://api.openai.com/v1/chat/completions
```

מזהה ה-`id` הוא מה שמעבירים לדגל `--models`.

## איך להוסיף גרסת prompt חדשה

צרו קובץ `prompts/<category>/v3.md` (system prompt מלא בעברית) והעבירו `--prompt-versions v1,v2,v3`. שם הקובץ (ללא הסיומת) הוא שם הגרסה.

## איך להוסיף תרחיש חדש

צרו קובץ JSON חדש תחת `scenarios/<category>/` לפי הסכימה:

```json
{
  "id": "unique_id",
  "category": "legal_content | seo_content | service_inquiry",
  "title": "כותרת קצרה",
  "real_context": {"source_url": "https://...", "note": "...", "excerpt_or_data": "..."},
  "input": {"brief": "הבריף בעברית", "inbound_message": "(רק ל-service_inquiry)"},
  "must_include": ["דרישות שחייבות להופיע"],
  "must_avoid": ["ניסוחים אסורים"]
}
```

## איך לקרוא את ה-leaderboard ולקבל החלטה

הפקודה `report` מפיקה טבלה ממוינת לפי `mean_final_score` (יורד), עם פירוק לפי קטגוריה, גרסת prompt ומודל:

| Rank | Category | Prompt | Model | N | Mean | Min | Max | Hard-fails |
|---|---|---|---|---|---|---|---|---|

- **Mean** — ממוצע הציון הסופי (0-100) על פני תרחישי הקטגוריה. גבוה יותר = טוב יותר.
- **N** — מספר התרחישים שנכללו בממוצע.
- **Hard-fails** — כמה פלטים נכשלו כשל קשיח (ראו למטה). אפילו hard-fail אחד הוא דגל אזהרה.

**קבלת החלטה:** בחרו את צירוף ה-prompt+model עם ה-Mean הגבוה ביותר בקטגוריה שמעניינת אתכם, ובלבד ש-`Hard-fails=0`. כך בוחרים גרסה על סמך מדידה. לדוגמה, בהרצת ההדגמה `v2` מנצח את `v1` בכל שלוש הקטגוריות.

> שימו לב: `judge_mode=heuristic_mock` בהרצות ללא מפתח אינו שיפוט איכות אמיתי — הוא לבדיקה והדגמה בלבד. להחלטות אמיתיות השתמשו במודל שיפוט אמיתי.

## ה-rubric וה-must_avoid hard-fail

`config/rubrics.yaml` מגדיר לכל קטגוריה קריטריונים משוקללים (1-5, סכום המשקלים 1.0). חישוב הציון:

```
overall_score = round(100 * Σ(weight_i * score_i / 5), 1)
```

בנוסף, לכל קטגוריה יש רשימת `must_avoid` — אילוצים בינאריים (למשל "הבטחת תוצאה"). **כל הפרה מציבה תקרה של 40/100 על הציון ומסמנת `hard_fail: true`.** זהו מנגנון בטיחות אתי: תוכן שמפר כללי אתיקה של לשכת עורכי הדין לא יכול לקבל ציון גבוה גם אם איכותו הכתיבתית טובה.

ציון אנושי (אם נוסף דרך `score`) ממוזג ל-`final_score` כממוצע של `overall_score` ו-`human_score*20`.

## הרצת הבדיקות

```bash
python -m pytest tests
```

## תיקיית `results/example_run/`

הרצת הדגמה אמיתית שנשמרה במאגר (MockProvider + שופט היוריסטי) על כל שלוש הקטגוריות ושתי גרסאות ה-prompt, כדי שאפשר יהיה לבדוק את מבנה הפלט וה-leaderboard מיד.
