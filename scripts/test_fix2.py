import sys, os, json
sys.path.insert(0, r"C:\LegalAgent")
os.chdir(r"C:\LegalAgent")

from src.hebrew_processor import fix_reversed_hebrew, _is_hebrew_reversed
from src.legal_knowledge import classify_legal_areas

results = []

# Test 1: reversed text detection
reversed_text = "\u05d3\u05e8\u05d1\u05dc\u05d2 \u05e8\u05d5\u05d0\u05d9\u05dc \u05d8\u05e4\u05d5\u05e9\u05d4 \u05d3\u05d5\u05d1\u05db \u05d9\u05e0\u05e4\u05dc"
is_rev = _is_hebrew_reversed(reversed_text)
fixed = fix_reversed_hebrew(reversed_text)
results.append({"test": "1-reversed_detection", "detected": is_rev, "changed": fixed != reversed_text})

# Check if fixed text contains expected correct words
results.append({"test": "1b-contains_correct", 
    "has_lpny": "\u05dc\u05e4\u05e0\u05d9" in fixed,
    "has_kvod": "\u05db\u05d1\u05d5\u05d3" in fixed,
    "has_hashofet": "\u05d4\u05e9\u05d5\u05e4\u05d8" in fixed})

# Test 2: normal text not changed
normal_text = "\u05dc\u05e4\u05e0\u05d9 \u05db\u05d1\u05d5\u05d3 \u05d4\u05e9\u05d5\u05e4\u05d8 \u05dc\u05d9\u05d0\u05d5\u05e8 \u05d2\u05dc\u05d1\u05e8\u05d3"
is_rev2 = _is_hebrew_reversed(normal_text)
unchanged = fix_reversed_hebrew(normal_text)
results.append({"test": "2-normal_unchanged", "detected_as_reversed": is_rev2, "unchanged": unchanged == normal_text})

# Test 3: legal area - no false positive from 'שר' inside 'משרד', 'אושר'
test_text3 = "\u05de\u05e9\u05e8\u05d3 \u05e2\u05d5\u05e8\u05db\u05d9 \u05d3\u05d9\u05df \u05d0\u05d5\u05e9\u05e8 \u05dc\u05e4\u05e2\u05d5\u05dc. \u05d4\u05e0\u05ea\u05d1\u05e2 \u05d4\u05d2\u05d9\u05e9 \u05db\u05ea\u05d1 \u05d4\u05d2\u05e0\u05d4. \u05ea\u05d1\u05d9\u05e2\u05ea \u05e4\u05d9\u05e6\u05d5\u05d9\u05d9\u05dd \u05d1\u05d2\u05d9\u05df \u05d4\u05e4\u05e8\u05ea \u05d7\u05d5\u05d6\u05d4."
areas3 = classify_legal_areas(test_text3)
primary3 = areas3[0]["area"] if areas3 else "none"
has_mnhli = any(a["area"] == "\u05de\u05e0\u05d4\u05dc\u05d9" for a in areas3)
mnhli_score = next((a["score"] for a in areas3 if a["area"] == "\u05de\u05e0\u05d4\u05dc\u05d9"), 0)
results.append({"test": "3-legal_area_fix", "primary": primary3, "expected": "\u05d0\u05d6\u05e8\u05d7\u05d9", 
    "mnhli_present": has_mnhli, "mnhli_score": mnhli_score,
    "fix_works": primary3 != "\u05de\u05e0\u05d4\u05dc\u05d9"})

with open(r"C:\LegalAgent\output\test_results.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("DONE")
