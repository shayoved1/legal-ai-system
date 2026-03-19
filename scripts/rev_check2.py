"""Quick check: is pdfplumber text reversed?"""
import json
from pathlib import Path

output_dir = Path("C:/LegalAgent/output")
results = []

for fname in sorted(output_dir.glob("*_full_analysis.json")):
    with open(fname, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    text = data.get("full_text", "")
    method = data.get("extraction_method", "?")
    llm = data.get("llm_analysis") or {}
    meta = llm.get("metadata") or {}
    
    # Check for known reversed patterns
    has_reversed = any(m in text for m in ["טפשמה", "ןיד", "טפושה", "דרבלג"])
    has_normal = any(m in text for m in ["בית המשפט", "פסק דין", "שופט"])
    
    results.append(f"{fname.name[:40]:40s} | method={method:15s} | len={len(text):6d} | reversed={'YES' if has_reversed else 'no ':3s} | normal={'YES' if has_normal else 'no '}")

out = "\n".join(results)
Path("C:/LegalAgent/output/rev2.txt").write_text(out, encoding="utf-8")
print("Written to output/rev2.txt")
