"""Check sections structure in analysis JSON."""
import json
from pathlib import Path

output = Path(r"C:\LegalAgent\output")
f = output / "ruling_sample_full_analysis.json"
data = json.loads(f.read_bytes().decode("utf-8"))

sections = data.get("sections", [])
with open(str(output / "sections_check.txt"), "w", encoding="utf-8") as out:
    out.write(f"Number of sections: {len(sections)}\n\n")
    for i, sec in enumerate(sections):
        out.write(f"Section {i}:\n")
        out.write(f"  keys: {list(sec.keys())}\n")
        title = sec.get("title", "?")
        stype = sec.get("section_type", "?")
        level = sec.get("level", "?")
        content_len = len(sec.get("content", ""))
        out.write(f"  title: {title[:80]}\n")
        out.write(f"  section_type: {stype}\n")
        out.write(f"  level: {level}\n")
        out.write(f"  content_len: {content_len}\n\n")

print("Done - see output/sections_check.txt")
