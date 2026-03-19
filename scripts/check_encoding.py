"""Check actual bytes in JSON file to determine encoding."""
import json
from pathlib import Path

f = Path(r"C:\LegalAgent\output\ruling_sample_full_analysis.json")
# Read raw bytes
raw = f.read_bytes()
print(f"File size: {len(raw)} bytes")
print(f"First 200 bytes hex: {raw[:200].hex()}")
print()

# Check if it starts with UTF-8 BOM
if raw[:3] == b'\xef\xbb\xbf':
    print("Has UTF-8 BOM")
else:
    print("No BOM")

# Try reading with different encodings
for enc in ["utf-8", "cp1255", "iso-8859-8", "windows-1252", "cp437"]:
    try:
        text = raw.decode(enc)
        sample = text[text.find('"text"'):text.find('"text"')+200] if '"text"' in text else text[:200]
        # Check Hebrew
        heb = sum(1 for c in sample if '\u0590' <= c <= '\u05FF')
        print(f"  {enc}: hebrew_chars={heb}, sample={repr(sample[:100])}")
    except Exception as e:
        print(f"  {enc}: ERROR - {e}")

# Also check: does the file have actual Hebrew bytes?
# Hebrew UTF-8 starts with 0xD7 (×) 
heb_bytes = sum(1 for i in range(len(raw)-1) if raw[i] == 0xD7 and 0x80 <= raw[i+1] <= 0xBF)
print(f"\nHebrew UTF-8 byte pairs (0xD7 xx): {heb_bytes}")

# Check for cp1255 Hebrew bytes (0xC0-0xFA)
cp1255_bytes = sum(1 for b in raw if 0xC0 <= b <= 0xFA)
print(f"CP1255 range bytes (0xC0-0xFA): {cp1255_bytes}")
