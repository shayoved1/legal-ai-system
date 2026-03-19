"""Check timeline_events content in JSON."""
import json
from pathlib import Path

output = Path(r"C:\LegalAgent\output")
files = sorted(output.glob("*_full_analysis.json"))

for f in files:
    data = json.loads(f.read_bytes().decode("utf-8"))
    events = data.get("timeline_events", [])
    if events:
        safe_name = f.stem[:40].encode('ascii', 'replace').decode('ascii')
        print(f"{safe_name}: {len(events)} events")
        first = events[0]
        print(f"  keys: {list(first.keys())}")
        print(f"  sample: date_text={first.get('date_text','?')}, category={first.get('category','?')}, desc_len={len(first.get('description',''))}")
        print()
    else:
        safe_name = f.stem[:40].encode('ascii', 'replace').decode('ascii')
        print(f"{safe_name}: 0 events")
