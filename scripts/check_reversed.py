"""Check if pdfplumber is extracting reversed Hebrew text."""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Check a few different analyzed files
output_dir = Path("C:/LegalAgent/output")
files = [
    "החלטה מינוי מומחה מוסכם עם הגדרות ברורות לסמכותו (2)_full_analysis.json",
    "פרוטוקול דיון אחרון 05.1.26_full_analysis.json",
    "כתב תביעה אברהמי מהנט_full_analysis.json",
    "ruling_sample_full_analysis.json",
]

result_lines = []
for fname in files:
    fpath = output_dir / fname
    if not fpath.exists():
        continue
    with open(fpath, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    text = data.get("full_text", "")[:500]
    method = data.get("extraction_method", "?")
    
    # Check for "reversed" Hebrew: if the word "בית" appears as "תיב"
    # Or if "המשפט" appears as "טפשמה"
    reversed_markers = ["טפשמה", "ןיד", "תיב", "טפושה", "דרבלג", "רואיל"]
    normal_markers = ["בית", "משפט", "דין", "שופט", "גלברד", "ליאור"]
    
    reversed_count = sum(1 for m in reversed_markers if m in text)
    normal_count = sum(1 for m in normal_markers if m in text)
    
    # Check LLM analysis for reversed names
    llm = data.get("llm_analysis") or {}
    meta = llm.get("metadata") or {}
    judge = meta.get("judge", "")
    plaintiff = meta.get("plaintiff", "")
    defendant = meta.get("defendant", "")
    
    result_lines.append(f"\n{'='*60}")
    result_lines.append(f"FILE: {fname[:50]}")
    result_lines.append(f"EXTRACTION: {method}")
    result_lines.append(f"REVERSED MARKERS: {reversed_count}, NORMAL MARKERS: {normal_count}")
    result_lines.append(f"JUDGE: '{judge}'")
    result_lines.append(f"PLAINTIFF: '{plaintiff}'")
    result_lines.append(f"DEFENDANT: '{defendant}'")
    result_lines.append(f"TEXT SAMPLE (first 200): {text[:200]}")
    
    # Check if text lines appear reversed
    lines = text.split('\n')
    for line in lines[:5]:
        line = line.strip()
        if len(line) > 10:
            # A line is likely reversed if Hebrew characters that normally start words
            # appear at the end of words
            words = line.split()
            result_lines.append(f"  LINE: {line[:80]}")

out = "\n".join(result_lines)
Path("C:/LegalAgent/output/reversed_check.txt").write_text(out, encoding="utf-8")
print("Done. Check output/reversed_check.txt")
