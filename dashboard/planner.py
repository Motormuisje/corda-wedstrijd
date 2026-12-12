"""Replan the agenda from a fatigue measurement plus the user's energy profile in Coere.

    result = planner.on_measurement("user_001", {"fatigue": 78, "battery": 35}, agenda, now)

fatigue: 0 (fresh) to 100 (exhausted)    battery: 100 (full) to 0 (empty)
Block:   {"title", "start": datetime, "end": datetime, "kind": "deep"|"light"|"meeting"|"break", "fixed": bool}

Demo without webcam:  python planner.py [--save]     (--save stores the event in Coere, 1 credit)
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import coere

FATIGUE_LIMIT = 65
BATTERY_LIMIT = 40
LEVEL_LIMIT = 100 - FATIGUE_LIMIT      # the same limit, seen as energy level
WORKDAY_END = "17:30"
DEFAULTS = {"peak_start": "09:00", "peak_end": "11:00", "break_minutes": 15}


PROFILE_KEYS = ("peak_start", "peak_end", "dip_start", "dip_end", "break_minutes")


def _clean(key: str, value) -> object | None:
    """Only a real HH:MM or a sane number of minutes gets through.

    Profile values end up in the page's markup and in its inline styles, and when they come from a
    cloud service they are somebody else's text. Nothing shaped wrong goes any further.
    """
    if key == "break_minutes":
        try:
            minutes = int(value)
        except (TypeError, ValueError):
            return None
        return minutes if 1 <= minutes <= 120 else None
    text = str(value)
    parts = text.split(":")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        return None
    h, m = int(parts[0]), int(parts[1])
    return f"{h:02d}:{m:02d}" if 0 <= h <= 23 and 0 <= m < 60 else None


def load_profile(user_id: str, local: dict | None = None) -> dict:
    """The person's peak, dip and break: their own measurements first, Coere only filling gaps.

    `known` lists what is genuinely this person's pattern rather than a default shape, whichever
    source it came from, because explain() may only claim a personal pattern for those.

    Coere is optional and off by default. Switched off it is not called at all, and the profile is
    entirely the one worked out on this laptop.
    """
    local = dict(local or {})
    local_known = set(local.pop("known", []) or [])
    local.pop("personal_share", None)

    from_coere: dict = {}
    if coere.ENABLED:
        try:
            page = coere._request("GET", f"/memories?user_id={quote(user_id, safe='')}&limit=100", timeout=5)
            for m in page.get("memories", []):
                for k, v in (m.get("metadata") or {}).items():
                    if k in PROFILE_KEYS and k not in from_coere:
                        clean = _clean(k, v)
                        if clean is not None:
                            from_coere[k] = clean
        except Exception as e:  # noqa: BLE001 - memory is optional
            coere.log.warning("coere profile failed: %s", e)

    profile = {**DEFAULTS, **from_coere}
    for key in ("wake_h", "chronotype"):           # carried through so the curve can be redrawn
        if local.get(key) is not None:
            profile[key] = local[key]
    for key in PROFILE_KEYS:                       # the person's own measurements outrank the cloud
        if key in local_known and local.get(key) is not None:
            clean = _clean(key, local[key])
            if clean is not None:
                profile[key] = clean
    known = (local_known & set(profile)) | set(from_coere)
    profile["known"] = sorted(known)
    profile["source"] = {"local": sorted(local_known), "coere": sorted(from_coere)}
    return profile


def is_tired(m: dict) -> bool:
    return m.get("fatigue", 0) >= FATIGUE_LIMIT or m.get("battery", 100) <= BATTERY_LIMIT


def _at(day: datetime, hhmm: str) -> datetime:
    h, mi = map(int, hhmm.split(":"))
    return day.replace(hour=h, minute=mi, second=0, microsecond=0)


def _next_workday(day: datetime) -> datetime:
    day += timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def _first_free(start: datetime, length: timedelta, busy: list[dict]) -> datetime:
    for b in sorted(busy, key=lambda x: x["start"]):
        if b["end"] <= start:
            continue
        if b["start"] >= start + length:
            break
        start = b["end"]
    return start


def replan(agenda: list[dict], now: datetime, profile: dict) -> list[dict]:
    """Break first, then light work; deep work moves to the next workday's peak. Fixed blocks never move."""
    now = now.replace(second=0, microsecond=0)
    today_end = _at(now, WORKDAY_END)
    keep, todo = [], []
    for b in sorted(agenda, key=lambda x: x["start"]):
        if b.get("fixed") or b["end"] <= now or b["start"].date() != now.date():
            keep.append(dict(b))
        elif b["start"] < now:  # in progress: keep the finished part, replan the rest
            keep.append({**b, "end": now})
            todo.append({**b, "start": now})
        else:
            todo.append(dict(b))

    tomorrow = _at(_next_workday(now), profile["peak_start"])

    def place(block: dict, earliest: datetime, **extra) -> dict:
        length = block["end"] - block["start"]
        start = _first_free(earliest, length, keep)
        new = {**block, "start": start, "end": start + length, **extra}
        keep.append(new)
        return new

    pause = timedelta(minutes=int(profile["break_minutes"]))
    place({"title": "Pauze", "start": now, "end": now + pause,
           "kind": "break", "fixed": False}, now, new=True)

    for b in [x for x in todo if x["kind"] != "deep"]:
        length = b["end"] - b["start"]
        fits = _first_free(now, length, keep) + length <= today_end
        place(b, now if fits else tomorrow, moved=True)
    for b in [x for x in todo if x["kind"] == "deep"]:
        place(b, tomorrow, moved=True)
    return sorted(keep, key=lambda x: x["start"])


def level(m: dict) -> float | None:
    """Energy 0-100: 100 - fatigue (eyes), averaged with "battery" if some sensor ever provides one."""
    parts = [x for x in (None if m.get("fatigue") is None else 100 - m["fatigue"], m.get("battery")) if x is not None]
    return sum(parts) / len(parts) if parts else None


def suggest(points: list[dict]) -> dict:
    """Which breathing exercise fits the last check. Simple rules; the exercises themselves live in index.html."""
    if not points:
        return {"id": "nulmeting", "why": "Eerst je nulmeting, daarna kunnen we vergelijken."}
    last, base = points[-1], points[0].get("breath_rpm")
    rpm, energy = last.get("breath_rpm"), last.get("level")
    if energy is not None and energy <= LEVEL_LIMIT:
        return {"id": "zucht", "why": "Je energie is laag. Kort en eenvoudig, neem daarna je pauze."}
    if rpm is not None and base is not None and rpm - base >= 3:
        return {"id": "uitademing", "why": "Je ademt sneller dan bij je start. Lang uitademen vertraagt je ritme."}
    if energy is not None and energy < 65:
        return {"id": "ritme", "why": "Je energie zakt. Een traag, vast ritme om even te herstellen."}
    return {"id": "box", "why": "Je energie is goed. Gebruik dit voor je aan zwaar werk begint."}


def _curve():
    """tools/energy_curve.py, if it can be reached. The dashboard still runs without it."""
    global _CURVE
    if _CURVE is None:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
            import energy_curve
            _CURVE = energy_curve
        except Exception as e:  # noqa: BLE001 - fall back to no forecast rather than a guess
            coere.log.warning("energy curve unavailable: %s", e)
            _CURVE = False
    return _CURVE or None


_CURVE = None


def forecast(points: list[tuple[datetime, float]], profile: dict) -> list[tuple[datetime, float]]:
    """Expected energy per half hour if the person simply works on.

    The shape is the day-curve from tools/energy_curve.py: sleep pressure building since waking, the
    body clock, and the early-afternoon dip, all of it bent towards this person's own measurements.
    It is shifted so it passes through their latest real measurement, so the forecast starts from
    where they actually are rather than from the average person.

    Without that curve there is no forecast at all, rather than a guessed trend line.
    """
    curve = _curve()
    if not points or curve is None:
        return []
    wake = profile.get("wake_h", 7.0)
    chronotype = profile.get("chronotype", "intermediate")

    def shape(when: datetime) -> float:
        return curve.published(when.hour + when.minute / 60, wake, chronotype)

    t, value = points[-1]
    offset = value - shape(t)             # anchor the published shape to where this person actually is
    out, end = [], _at(t, WORKDAY_END)
    while t + timedelta(minutes=30) <= end:
        t += timedelta(minutes=30)
        out.append((t, max(0.0, min(100.0, shape(t) + offset))))
    return out


def explain(m: dict, now: datetime, profile: dict) -> str:
    """Only claims a personal pattern when Coere really returned it."""
    values = [f"{label} {round(m[k])}/100" for k, label in (("fatigue", "vermoeidheid"), ("battery", "energie"))
              if m.get(k) is not None]
    text = f"Tijd om te vertragen ({', '.join(values)})."
    known = profile["known"]
    if {"dip_start", "dip_end"} <= set(known) and profile["dip_start"] <= f"{now:%H:%M}" <= profile["dip_end"]:
        text += f" Dat past bij je vaste dip tussen {profile['dip_start']} en {profile['dip_end']}."
    if {"peak_start", "peak_end"} <= set(known):
        text += (f" Je diepe werk staat nu op de volgende werkdag, vanaf je piekmoment "
                 f"({profile['peak_start']}-{profile['peak_end']}).")
    else:
        text += " Je diepe werk staat nu op de volgende werkdag."
    return text


def on_measurement(user_id: str, m: dict, agenda: list[dict], now: datetime | None = None,
                   profile: dict | None = None) -> dict:
    """Call this with a smoothed score, and not again until the user has recovered.
    Pass a profile loaded earlier to avoid waiting for the network."""
    now = now or datetime.now()
    if not is_tired(m):
        return {"replanned": False, "agenda": agenda, "message": ""}
    profile = profile or load_profile(user_id)
    return {"replanned": True, "agenda": replan(agenda, now, profile), "message": explain(m, now, profile)}


def event_text(m: dict, now: datetime) -> str:
    return (f"On {now:%A %d %B %Y} at {now:%H:%M} I was tired at my computer "
            f"(fatigue {m.get('fatigue')}/100) and my deep work was postponed.")


def demo_agenda(day: datetime) -> list[dict]:
    def b(title, start, end, kind, fixed=False):
        return {"title": title, "start": _at(day, start), "end": _at(day, end), "kind": kind, "fixed": fixed}
    return [
        b("Teamoverleg", "09:00", "10:00", "meeting", True),
        b("Klantgesprek", "11:00", "12:00", "meeting", True),
        b("Voorstel schrijven", "13:30", "15:00", "deep"),
        b("Cijfers analyseren", "15:00", "16:00", "deep"),
        b("Call leverancier", "16:00", "16:30", "meeting", True),
        b("Mails beantwoorden", "16:30", "17:00", "light"),
    ]


def show(agenda: list[dict]) -> None:
    for x in agenda:
        tag = " [nieuw]" if x.get("new") else " [verplaatst]" if x.get("moved") else ""
        print(f"  {x['start']:%d/%m %H:%M}-{x['end']:%H:%M}  {x['title']}{tag}")


if __name__ == "__main__":
    now = datetime(2026, 12, 14, 14, 5)  # Monday, fixed so the demo is repeatable
    measurement = {"fatigue": 78, "battery": 35}
    before = demo_agenda(now)
    print("VOOR"); show(before)
    out = on_measurement("user_001", measurement, before, now)
    print("\n" + out["message"] + "\n\nNA"); show(out["agenda"])
    if "--save" in sys.argv:
        job = coere._add_blocking("user_001", {"text": event_text(measurement, now)}, wait=True) or {}
        print("\nCoere:", job.get("status"))
