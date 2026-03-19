"""Verify the analysis data is actually correct and readable."""
import json
from pathlib import Path

output = Path(r"C:\LegalAgent\output")

# Check one file thoroughly
f = output / "ruling_sample_full_analysis.json"
data = json.loads(f.read_bytes().decode("utf-8"))

# Check all critical fields
checks = []

# 1. full_text
ft = data.get("full_text", "")
heb_ft = sum(1 for c in ft[:2000] if '\u0590' <= c <= '\u05FF')
checks.append(f"full_text: {len(ft)} chars, {heb_ft} Hebrew in first 2000")

# 2. text_preview  
tp = data.get("text_preview", "")
heb_tp = sum(1 for c in tp if '\u0590' <= c <= '\u05FF')
checks.append(f"text_preview: {len(tp)} chars, {heb_tp} Hebrew")

# 3. LLM summary
llm = data.get("llm_analysis", {})
summary = llm.get("summary_hebrew", "")
heb_s = sum(1 for c in summary if '\u0590' <= c <= '\u05FF')
checks.append(f"summary_hebrew: {len(summary)} chars, {heb_s} Hebrew")

# 4. key_arguments
args = llm.get("key_arguments", [])
checks.append(f"key_arguments: {len(args)} items")

# 5. decision
dec = llm.get("decision", "")
heb_d = sum(1 for c in dec if '\u0590' <= c <= '\u05FF')
checks.append(f"decision: {len(dec)} chars, {heb_d} Hebrew")

# 6. court_reasoning
cr = llm.get("court_reasoning", "")
heb_cr = sum(1 for c in cr if '\u0590' <= c <= '\u05FF')
checks.append(f"court_reasoning: {len(cr)} chars, {heb_cr} Hebrew")

# 7. metadata
meta = llm.get("metadata", {})
checks.append(f"metadata keys: {list(meta.keys())}")
checks.append(f"doc_type: {meta.get('document_type', 'MISSING')}, has_hebrew={any(chr(c) >= chr(0x590) for c in meta.get('document_type','').encode('utf-32-le'))}")

# 8. citations
cits = data.get("citations", [])
checks.append(f"citations: {len(cits)} items")
if cits:
    first_cit = cits[0]
    checks.append(f"  first citation keys: {list(first_cit.keys())}")

# 9. timeline_events
events = data.get("timeline_events", [])
checks.append(f"timeline_events: {len(events)} items")

# 10. sections
sects = data.get("sections", [])
checks.append(f"sections: {len(sects)} items")

# 11. text_quality
tq = data.get("text_quality", {})
checks.append(f"text_quality: {tq}")

# 12. legal_terms
lt = data.get("legal_terms", [])
checks.append(f"legal_terms: {len(lt)} items")

# 13. detected_doc_type
ddt = data.get("detected_doc_type", "")
checks.append(f"detected_doc_type: '{ddt}'")

# 14. extraction_method
em = data.get("extraction_method", "")
checks.append(f"extraction_method: '{em}'")

# 15. primary_legal_area
pla = data.get("primary_legal_area", "")
checks.append(f"primary_legal_area: '{pla}'")

# Write results
with open(str(output / "verify_result.txt"), "w", encoding="utf-8") as out:
    out.write("=== ANALYSIS DATA VERIFICATION ===\n\n")
    for c in checks:
        out.write(c + "\n")
    out.write("\n\n=== CONCLUSION ===\n")
    has_hebrew_text = heb_ft > 500
    has_hebrew_summary = heb_s > 30
    has_key_args = len(args) > 0
    has_decision = heb_d > 10
    all_ok = has_hebrew_text and has_hebrew_summary and has_key_args and has_decision
    out.write(f"Hebrew text: {'OK' if has_hebrew_text else 'FAIL'}\n")
    out.write(f"Hebrew summary: {'OK' if has_hebrew_summary else 'FAIL'}\n")
    out.write(f"Key arguments: {'OK' if has_key_args else 'FAIL'}\n")
    out.write(f"Decision: {'OK' if has_decision else 'FAIL'}\n")
    out.write(f"OVERALL: {'ALL OK' if all_ok else 'ISSUES FOUND'}\n")

print("Done - see output/verify_result.txt")
