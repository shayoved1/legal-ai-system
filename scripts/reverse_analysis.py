"""Show actual reversed vs normal text samples."""
import json
from pathlib import Path

output_dir = Path("C:/LegalAgent/output")
results = []

# One reversed file
with open(output_dir / "החלטה חשובה_full_analysis.json", "r", encoding="utf-8") as f:
    data = json.load(f)
text = data["full_text"]
results.append("=== REVERSED FILE (החלטה חשובה) ===")
for line in text.split('\n')[:15]:
    line = line.strip()
    if len(line) > 5:
        results.append(f"  ORIG: {line[:80]}")
        results.append(f"  FLIP: {line[:80][::-1]}")
        results.append("")

results.append("\n=== NORMAL FILE (ruling_sample) ===")
with open(output_dir / "ruling_sample_full_analysis.json", "r", encoding="utf-8") as f:
    data = json.load(f)
text = data["full_text"]
for line in text.split('\n')[:10]:
    line = line.strip()
    if len(line) > 5:
        results.append(f"  TEXT: {line[:80]}")

# Also test: is it per-line reversal or per-word?
results.append("\n=== WORD ORDER TEST ===")
with open(output_dir / "החלטה חשובה_full_analysis.json", "r", encoding="utf-8") as f:
    data = json.load(f)
text = data["full_text"]
for line in text.split('\n')[:10]:
    line = line.strip()
    if len(line) > 10:
        # Try reversing each word
        words = line.split()
        word_reversed = ' '.join(w[::-1] for w in words)
        # Try reversing word order
        order_reversed = ' '.join(reversed(words))
        # Try reversing entire line
        full_reversed = line[::-1]
        results.append(f"  ORIG:       {line[:100]}")
        results.append(f"  WORD_REV:   {word_reversed[:100]}")
        results.append(f"  ORDER_REV:  {order_reversed[:100]}")
        results.append(f"  FULL_REV:   {full_reversed[:100]}")
        results.append("")

out = "\n".join(results)
Path("C:/LegalAgent/output/reverse_analysis.txt").write_text(out, encoding="utf-8")
print("Done -> output/reverse_analysis.txt")
