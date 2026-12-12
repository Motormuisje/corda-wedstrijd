"""End-to-end check of the Coere integration with a throwaway resident. Costs 2 credits."""
import sys
import time
import uuid

import coere

rid = f"check_{uuid.uuid4().hex[:12]}"
ok = True
try:
    job = coere._add_blocking(rid, {"text": "De bewoner staat elke ochtend om 7 uur op en is vegetarisch."}, wait=True)
    status = (job or {}).get("status")
    added = ((job or {}).get("result") or {}).get("added", 0)
    print(f"add: status={status} added={added}")
    if status != "done" or added <= 0:
        ok = False

    # Search index lags a few seconds behind a finished add; Coere stores memories in English.
    results = []
    for _ in range(3):
        time.sleep(3)
        results = coere.search(rid, "what time does the user get up")
        if results:
            break
    print(f"search: {len(results)} result(s)" + (f", top: {results[0].get('text')!r}" if results else ""))
    if not results:
        ok = False
finally:
    coere.delete_resident(rid)
    print(f"delete: {rid}")

print("OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
