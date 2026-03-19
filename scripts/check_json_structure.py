"""Check actual JSON structure - what keys exist."""
import json
from pathlib import Path

f = Path(r"C:\LegalAgent\output\ruling_sample_full_analysis.json")
data = json.loads(f.read_bytes().decode("utf-8"))

# Print all top-level keys and their types/lengths
for key in data:
    val = data[key]
    if isinstance(val, str):
        heb = sum(1 for c in val if '\u0590' <= c <= '\u05FF')
        print(f"  {key}: str, len={len(val)}, hebrew_chars={heb}")
    elif isinstance(val, list):
        print(f"  {key}: list, len={len(val)}")
    elif isinstance(val, dict):
        print(f"  {key}: dict, keys={list(val.keys())[:10]}")
    elif isinstance(val, (int, float)):
        print(f"  {key}: {type(val).__name__}, value={val}")
    elif val is None:
        print(f"  {key}: None")
    else:
        print(f"  {key}: {type(val).__name__}")

# Check if text is empty
text = data.get("text", "MISSING")
print(f"\ntext field: type={type(text).__name__}, len={len(text) if isinstance(text, str) else 'N/A'}")
print(f"text repr[:200]: {repr(text[:200]) if isinstance(text, str) and text else repr(text)}")

# Check text_preview
tp = data.get("text_preview", "MISSING")
print(f"text_preview: type={type(tp).__name__}, len={len(tp) if isinstance(tp, str) else 'N/A'}")
if isinstance(tp, str) and tp:
    heb = sum(1 for c in tp if '\u0590' <= c <= '\u05FF')
    print(f"text_preview hebrew: {heb}/{len(tp)}")
    
# Check llm_analysis structure
llm = data.get("llm_analysis", {})
if llm:
    print(f"\nllm_analysis keys: {list(llm.keys())}")
    for k, v in llm.items():
        if isinstance(v, str):
            heb = sum(1 for c in v if '\u0590' <= c <= '\u05FF')
            print(f"  llm.{k}: str, len={len(v)}, hebrew={heb}")
        elif isinstance(v, dict):
            print(f"  llm.{k}: dict, keys={list(v.keys())[:5]}")
        elif isinstance(v, list):
            print(f"  llm.{k}: list, len={len(v)}")
        else:
            print(f"  llm.{k}: {type(v).__name__}")
