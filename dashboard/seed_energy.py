"""Seed a SIMULATED energy profile for the demo user in Coere (say so in the video).

    python seed_energy.py          # reset user_001 and seed it (about 6 credits)
    python seed_energy.py --show   # only show what Coere knows (1 credit)
"""
import sys
import time

import coere

USER = "user_001"

# (text Coere remembers, metadata the planner reads back)
SEED = [
    ("I work at a computer all day. My best focus for deep work is between 09:00 and 11:00.",
     {"peak_start": "09:00", "peak_end": "11:00"}),
    ("My energy usually drops between 13:30 and 15:00, almost every workday.",
     {"dip_start": "13:30", "dip_end": "15:00"}),
    ("When I am tired, a 15 minute walk away from the screen helps me recover best.",
     {"break_minutes": 15}),
    ("After more than two hours of meetings in a row I am exhausted and make mistakes in deep work.", {}),
    ("When I am tired I can still handle light tasks such as email and administration.", {}),
]


def seed() -> bool:
    coere.delete_resident(USER)
    ok = True
    for i, (text, meta) in enumerate(SEED, 1):
        payload = {"text": text, **({"metadata": meta} if meta else {})}
        job = coere._add_blocking(USER, payload, wait=True) or {}
        added = (job.get("result") or {}).get("added", 0)
        ok = ok and job.get("status") == "done" and added > 0
        print(f"[{i}/{len(SEED)}] {job.get('status')} +{added}")
    time.sleep(4)
    return ok


if __name__ == "__main__":
    ok = True if "--show" in sys.argv else seed()
    print("\n" + (coere.get_context(USER, "tired in the afternoon") or "(Coere weet nog niets)"))
    sys.exit(0 if ok else 1)
