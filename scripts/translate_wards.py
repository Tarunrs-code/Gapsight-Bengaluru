"""Run once: writes Kannada and Hindi ward names using your GEMINI_API_KEY."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.services import ai

key = os.environ.get("GEMINI_API_KEY") or sys.exit("Set GEMINI_API_KEY first")
with open("data/bbmp_wards.geojson", encoding="utf-8") as f:
    names = [x["properties"]["ward_name"] for x in json.load(f)["features"]]
path = "frontend/static/js/wards_i18n.json"

out = {}
if os.path.exists(path):          # resume from an earlier run
    with open(path, encoding="utf-8") as f:
        out = json.load(f)

todo = [n for n in names if n not in out]

for i in range(0, len(todo), 20):  # smaller batches, fewer mistakes
    batch = todo[i:i + 20]
    for attempt in range(3):
        text = ai._call(key, "Write each Bengaluru ward name in Kannada script and in Hindi (Devanagari). "
                        "Reply with ONLY a valid JSON object: {english name: [kannada, hindi]}.",
                        [{"text": json.dumps(batch)}])
        try:
            got = json.loads(text[text.index("{"):text.rindex("}") + 1])
            break
        except ValueError as e:
            print(f"Bad reply (attempt {attempt + 1}): {e}")
            print(text)
    else:
        print("Skipping this batch, run the script again later")
        continue

    out.update({n: got[n] for n in batch if isinstance(got.get(n), list) and len(got[n]) == 2})
    with open(path, "w", encoding="utf-8") as f:   # save after every batch
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(len(out), "of", len(names), "done")

missing = [n for n in names if n not in out]
print("Saved", len(out), "ward names;", len(missing), "missing")