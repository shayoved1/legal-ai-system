"""Check actual Hebrew content in JSON files - verify it's properly encoded."""
import json
from pathlib import Path

output = Path(r"C:\LegalAgent\output")
files = sorted(output.glob("*_full_analysis.json"))
print(f"TOTAL FILES: {len(files)}")

# Read each file with explicit UTF-8
results = []
for f in files:
    data = json.loads(f.read_bytes().decode("utf-8"))
    text = data.get("text", "")
    chars = len(text)
    
    # Count actual Hebrew
    heb_count = sum(1 for c in text[:2000] if '\u0590' <= c <= '\u05FF')
    sample_len = min(len(text), 2000)
    heb_pct = round(heb_count / sample_len * 100) if sample_len > 0 else 0
    
    llm = data.get("llm_analysis", {}) or {}
    summary = llm.get("summary_hebrew", "") or ""
    summary_heb = sum(1 for c in summary if '\u0590' <= c <= '\u05FF')
    
    doc_type = data.get("detected_doc_type", "?")
    llm_type = llm.get("metadata", {}).get("document_type", "?")
    
    status = "OK" if heb_pct > 30 else "BAD"
    results.append((f.stem[:50], chars, heb_pct, doc_type, llm_type, status, summary_heb, len(summary)))

# Print results as ASCII-safe
print(f"\n{'='*80}")
for name, chars, heb_pct, doc_type, llm_type, status, sum_heb, sum_len in results:
    # Encode name safely
    safe_name = name.encode('ascii', 'replace').decode('ascii')[:40]
    print(f"[{status}] {safe_name:40s} | chars={chars:>7d} | heb={heb_pct:>3d}% | type={doc_type} | sum_heb={sum_heb}/{sum_len}")

ok_count = sum(1 for r in results if r[5] == "OK")
bad_count = sum(1 for r in results if r[5] == "BAD")
print(f"\nOK: {ok_count}, BAD: {bad_count}")

# Show one text sample
sample_file = files[0]
data = json.loads(sample_file.read_bytes().decode("utf-8"))
text = data.get("text", "")
# Write sample to file for inspection
Path(r"C:\LegalAgent\output\text_sample.txt").write_text(text[:500], encoding="utf-8")
print(f"\nWrote text sample (500 chars) from {sample_file.name} to text_sample.txt")
