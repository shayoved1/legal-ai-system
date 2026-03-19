"""Test the reversed Hebrew fix."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.hebrew_processor import fix_reversed_hebrew, _is_hebrew_reversed

results = []

# Test 1: reversed text
reversed_text = 'דרבלג רואיל טפושה דובכ ינפל\nביבא לתב םולשה טפשמ תיב'
is_rev = _is_hebrew_reversed(reversed_text)
fixed = fix_reversed_hebrew(reversed_text)
results.append(f"TEST 1 - Reversed text detection: {is_rev}")
results.append(f"  Input:  {reversed_text[:60]}")
results.append(f"  Output: {fixed[:60]}")
results.append(f"  Expected 'לפני כבוד השופט ליאור גלברד': {'לפני כבוד השופט ליאור גלברד' in fixed}")
results.append(f"  Expected 'בית משפט השלום תל אביב': {'בית משפט השלום תל אביב' in fixed}")
results.append("")

# Test 2: normal text should NOT change
normal_text = 'לפני כבוד השופט ליאור גלברד\nבית משפט השלום תל אביב'
is_rev2 = _is_hebrew_reversed(normal_text)
unchanged = fix_reversed_hebrew(normal_text)
results.append(f"TEST 2 - Normal text detection: {is_rev2} (expected False)")
results.append(f"  Unchanged: {unchanged == normal_text}")
results.append("")

# Test 3: text with numbers - should not reverse numbers
mixed_text = 'טפשמ תיב 2024 ןיד רבד 1234/56'
is_rev3 = _is_hebrew_reversed(mixed_text)
fixed3 = fix_reversed_hebrew(mixed_text)
results.append(f"TEST 3 - Mixed text detection: {is_rev3}")
results.append(f"  Input:  {mixed_text}")
results.append(f"  Output: {fixed3}")
results.append("")

# Test 4: test on actual analysis file content (if exists)
import json
from pathlib import Path
analysis_dir = Path(r"C:\LegalAgent\output")
for f in sorted(analysis_dir.glob("*_full_analysis.json"))[:2]:
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        preview = data.get("text_preview", "")[:200]
        is_rev_file = _is_hebrew_reversed(preview)
        fixed_preview = fix_reversed_hebrew(preview)
        results.append(f"TEST FILE: {f.name}")
        results.append(f"  Is reversed: {is_rev_file}")
        results.append(f"  Preview (first 80): {preview[:80]}")
        results.append(f"  Fixed   (first 80): {fixed_preview[:80]}")
        results.append("")
    except Exception as e:
        results.append(f"  Error: {e}")

# Test 5: Legal area classification without false positives
from src.legal_knowledge import classify_legal_areas
test_text = "משרד עורכי דין אושר לפעול. הנתבע הגיש כתב הגנה. תביעת פיצויים בגין הפרת חוזה."
areas = classify_legal_areas(test_text)
results.append(f"TEST 5 - Legal area classification:")
results.append(f"  Text: {test_text}")
for a in areas[:3]:
    results.append(f"  Area: {a['area']} (score={a['score']}, keywords={a['matched_keywords'][:5]})")
# Check that מנהלי is NOT the top area
if areas:
    results.append(f"  Primary area: {areas[0]['area']} (expected: אזרחי)")
    results.append(f"  'שר' false positive fixed: {'מנהלי' != areas[0]['area']}")
results.append("")

out_file = Path(r"C:\LegalAgent\output\test_fix_results.txt")
out_file.write_text("\n".join(results), encoding="utf-8")
print(f"Results written to {out_file}")
for r in results:
    print(r)
