"""Check doc type detection vs LLM type across all files."""
import json
from pathlib import Path

output = Path(r"C:\LegalAgent\output")
files = sorted(output.glob("*_full_analysis.json"))

results = []
for f in files:
    data = json.loads(f.read_bytes().decode("utf-8"))
    rule_type = data.get("detected_doc_type", "?")
    llm = data.get("llm_analysis", {}) or {}
    llm_type = llm.get("metadata", {}).get("document_type", "?")
    conf = llm.get("confidence", 0)
    name = f.stem.replace("_full_analysis", "")
    results.append((name, rule_type, llm_type, conf))

with open(str(output / "doctype_comparison.txt"), "w", encoding="utf-8") as out:
    out.write("=== DOC TYPE: Rule-based vs LLM ===\n\n")
    for name, rule, llm, conf in results:
        match = "MATCH" if rule == llm else "MISMATCH"
        out.write(f"[{match}] {name}\n")
        out.write(f"  Rule-based: {rule}\n")
        out.write(f"  LLM:        {llm} (conf={conf})\n\n")
    
    unknown_count = sum(1 for _, r, _, _ in results if r == "unknown")
    total = len(results)
    out.write(f"\nSUMMARY: {unknown_count}/{total} detected as 'unknown' by rule-based classifier\n")

print("Done - see output/doctype_comparison.txt")
