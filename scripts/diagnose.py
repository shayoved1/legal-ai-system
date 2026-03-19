"""Diagnostic script to check analysis quality."""
import json
from pathlib import Path

output = Path(r"C:\LegalAgent\output")
files = sorted(output.glob("*_full_analysis.json"))
print(f"=== FOUND {len(files)} ANALYSIS FILES ===\n")

problems = []

for f in files:
    try:
        data = json.load(open(f, "r", encoding="utf-8"))
    except Exception as e:
        print(f"ERROR reading {f.name}: {e}")
        problems.append((f.stem, f"JSON parse error: {e}"))
        continue

    text = data.get("text", "")
    llm = data.get("llm_analysis", {})
    chars = data.get("char_count", len(text))
    doc_type = data.get("detected_doc_type", "?")
    extraction = data.get("extraction_method", "?")
    quality = data.get("quality_score", "?")
    hebrew_pct = data.get("hebrew_percentage", "?")

    # LLM analysis
    llm_type = llm.get("metadata", {}).get("document_type", "?") if llm else "NO LLM"
    llm_conf = llm.get("metadata", {}).get("confidence", "?") if llm else "?"
    summary = (llm.get("summary_hebrew", "") or "")[:100] if llm else "NONE"
    key_args = llm.get("key_arguments", []) if llm else []
    risks = llm.get("risks", []) if llm else []

    # Citations
    citations = data.get("citations", [])
    timeline = data.get("timeline", [])
    structure = data.get("document_structure", {})
    sections = structure.get("sections", []) if isinstance(structure, dict) else []

    # Check actual Hebrew in text
    if text:
        sample = text[:2000]
        hebrew_chars = sum(1 for c in sample if "\u0590" <= c <= "\u05FF")
        actual_heb = round(hebrew_chars / len(sample) * 100)
    else:
        actual_heb = 0

    short = f.stem[:55]
    print(f"--- {short} ---")
    print(f"  chars={chars}, method={extraction}, quality={quality}%, hebrew={hebrew_pct}% (actual={actual_heb}%)")
    print(f"  doc_type={doc_type}, llm_type={llm_type}, conf={llm_conf}")
    print(f"  citations={len(citations)}, timeline={len(timeline)}, sections={len(sections)}")
    print(f"  key_args={len(key_args)}, risks={len(risks)}")
    print(f"  summary: {summary[:80]}")
    
    # Identify problems
    if chars < 200:
        problems.append((short, f"CRITICAL: Only {chars} chars extracted - text extraction FAILED"))
        print(f"  *** PROBLEM: Only {chars} chars - extraction likely failed ***")
    if actual_heb == 0 and chars > 100:
        problems.append((short, f"CRITICAL: 0% Hebrew in {chars} chars - garbled text"))
        print(f"  *** PROBLEM: 0% Hebrew in extracted text - garbled/corrupted ***")
    if doc_type == "unknown":
        problems.append((short, f"WARNING: doc_type=unknown, llm says {llm_type}"))
    if not summary or summary == "NONE":
        problems.append((short, "WARNING: No LLM summary"))
    if len(key_args) == 0:
        problems.append((short, "INFO: No key arguments from LLM"))
    print()

print("\n" + "=" * 60)
print(f"PROBLEMS FOUND: {len(problems)}")
print("=" * 60)
for name, issue in problems:
    print(f"  [{name[:40]}] {issue}")
