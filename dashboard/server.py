"""Local dashboard server: measurements in, replanned agenda out. Standard library only.

    python server.py            # demo day (Monday 14 Dec from 13:00), 60x faster: half an hour = 30 seconds
    python server.py --clock    # real time: one check every half hour
    python server.py --learn    # with --clock: also save real tired moments in Coere (1 credit each)

Flow: breathing exercise (its free-breathing block is the start measurement), then a check every half hour.
Each check averages what the sensors send for a few seconds. Only checks can change the agenda.

The measuring code sends JSON, about once a second (camera and sonar may post separately):

    POST http://localhost:8000/measure
    {"fatigue": 0-100, "blink_ms": 236, "perclos": 0.4, "blinks_min": 21}     camera, over the last minute
    {"breath_rpm": 14.2, "breath_wave": [last 30 seconds, -1..1]}             sonar, confirmed readings only

sensors.py does this with Anas's code.
"""
from __future__ import annotations

import json
import math
import os
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import coere
import planner

USER = "user_001"                                   # the name Coere knows, if Coere is switched on
PERSON = os.environ.get("PERSON", "")               # the name our own measurements are filed under
TOOLS = Path(os.environ.get("TOOLS", "")) if os.environ.get("TOOLS") else Path(__file__).resolve().parent.parent / "tools"
def _arg(name: str, fallback):
    """--name VALUE from the command line."""
    if name in sys.argv:
        spot = sys.argv.index(name) + 1
        if spot < len(sys.argv):
            return type(fallback)(sys.argv[spot])
    return fallback


PORT = _arg("--port", 8000)
REAL_CLOCK = "--clock" in sys.argv
# Sending anything to Coere takes both --learn and Coere being switched on (COERE_ENABLED=1).
LEARN = "--learn" in sys.argv and REAL_CLOCK
SPEED = 1 if REAL_CLOCK else 60
DEMO_START = datetime(2026, 12, 14, 13, 0)
CHECK_EVERY = timedelta(minutes=30)
START_S = 55        # into the free-breathing block: by then the rolling eye (60 s) and breathing (40 s) values are clean
CHECK_S = 5         # half-hourly check: reads the same rolling values
SAMPLE_S = 10       # a check averages what came in during the last seconds
MIN_DROP = 10       # the agenda only changes if the energy level is this much below the user's own start
STALE_S = 10                        # a live value older than this counts as "no signal"
SENSORS = {"fatigue": "camera", "blink_ms": "camera", "perclos": "camera", "blinks_min": "camera",
           "blink_count": "camera", "battery": "sonar", "breath_rpm": "sonar", "breath_wave": "sonar"}
MEASURED = ("fatigue", "battery", "breath_rpm", "blink_ms", "perclos", "blinks_min", "blink_count")
UPPER = {"blink_ms": 2000.0, "blinks_min": 200.0, "blink_count": 5000.0}       # others: 100
SAVE_DIR = Path(__file__).resolve().parent.parent / "experiments" / "watch"
PAGE = Path(__file__).with_name("index.html")        # the full view, for the exercise and the demo
PANEL = Path(__file__).with_name("panel.html")       # the small corner panel, for while you work
LOGO = Path(__file__).with_name("ome-logo.png")

# Simulated morning for key D: one row per half hour from 09:00 to 14:00, played back in SIM_S seconds.
SIM_S = 10
SIM_START = datetime(2026, 12, 14, 9, 0)
SIM = {"fatigue":    [18, 20, 22, 25, 30, 34, 38, 43, 50, 62, 78],
       "breath_rpm": [14, 14, 14, 14, 13.5, 13, 13, 12.5, 12, 11.5, 11]}     # slower when drowsy


def _at_hours(day: datetime, at_h: float) -> datetime:
    hour, minute = divmod(int(round(at_h * 60)), 60)
    return day.replace(hour=min(23, hour), minute=minute, second=0, microsecond=0)


def agenda_blocks(day: datetime):
    """Today's real tasks, laid out by tools/agenda.py against the predicted energy curve.

    This is where the two planners meet: agenda.py decides where the work belongs on a normal day,
    and planner.py rearranges it when a measurement says the person is tired. None means there are
    no tasks, and the dashboard falls back to its demo day.
    """
    try:
        sys.path.insert(0, str(TOOLS.resolve()))
        import agenda
        import energy_curve
        import fatigue_summary
        data = agenda.load()
        setup = agenda.settings_for(data, PERSON)
        tasks = agenda.open_tasks(data, PERSON)
        if not tasks:
            return None
        measurements = energy_curve.measurements_from(fatigue_summary.sessions(PERSON))
        placed, unplaced, _energy = agenda.plan_day(tasks, setup, measurements)
        start_h = energy_curve.hours(setup["day_start"])
        blocks = []
        for task in placed:
            begin = _at_hours(day, start_h + task["slot"] * agenda.SLOT_H)
            blocks.append({"title": task["name"], "start": begin,
                           "end": begin + timedelta(minutes=task["minutes"]),
                           # intensity 1-5 from agenda.py, in the words this dashboard already uses
                           "kind": "deep" if task["intensity"] >= 4 else
                                   "meeting" if task.get("at") else "light",
                           "fixed": bool(task.get("at"))})
        print(f"Agenda: {len(blocks)} taak/taken uit data/agenda.json"
              + (f", {len(unplaced)} pasten niet" if unplaced else ""), flush=True)
        return blocks or None
    except Exception as e:  # noqa: BLE001 - the dashboard must start without the task list
        print(f"Eigen agenda niet gelezen ({e}); demodag.", flush=True)
        return None


class State:
    def __init__(self):
        self.lock = threading.RLock()
        self.profile = {**planner.DEFAULTS, "known": []}
        self.reset()

    def reset(self):
        with self.lock:
            self.run = object()         # a replan started before a reset is discarded
            self.values: dict = {}      # name -> (value, received at)
            self.points: list[dict] = []
            self.window = None          # measurement in progress
            self.notes = {"camera": ("", 0.0), "sonar": ("", 0.0)}
            self.fake_at = None         # last time a sensor sent made-up data (sensors.py --dry-run)
            self.started = False        # demo clock stands still until the start measurement is done
            self.elapsed = 0.0          # demo seconds already counted
            self.running_since = None
            self.exercise_at = None     # breathing exercise on screen: no checks, demo clock paused
            self.sim_start = None
            self.message = ""
            self.replanned = False
            self.armed = True
            self.kss = None             # self-rating, given once per session before anything is measured
            self.agenda = agenda_blocks(self.now()) or planner.demo_agenda(self.now())

    def simulate(self):
        with self.lock:
            self.reset()
            self.sim_start = time.monotonic()
            self.agenda = planner.demo_agenda(SIM_START)

    # ---- time ----
    def _sim_pos(self) -> float:
        last = len(SIM["fatigue"]) - 1
        return min(1.0, (time.monotonic() - self.sim_start) / SIM_S) * last

    def now(self) -> datetime:
        if self.sim_start is not None:
            return SIM_START + self._sim_pos() * CHECK_EVERY
        if REAL_CLOCK:
            return datetime.now()
        run = time.monotonic() - self.running_since if self.running_since is not None else 0
        t = DEMO_START + timedelta(seconds=(self.elapsed + run) * SPEED)
        return min(t, planner._at(DEMO_START, planner.WORKDAY_END))

    def _sync_clock(self):
        run = self.started and self.exercise_at is None
        if run and self.running_since is None:
            self.running_since = time.monotonic()
        elif not run and self.running_since is not None:
            self.elapsed += time.monotonic() - self.running_since
            self.running_since = None

    def exercise(self, on: bool):
        with self.lock:
            self.exercise_at = time.monotonic() if on else None
            if on and self.window is not None:
                self.window = None      # a check during paced breathing would be meaningless
            self._sync_clock()

    def next_check(self) -> datetime | None:
        if not self.points or self.sim_start is not None:
            return None
        t = self.points[-1]["time"] + CHECK_EVERY
        return t if t <= planner._at(t, planner.WORKDAY_END) else None

    # ---- measuring ----
    def _current(self) -> dict:
        """Fresh live values. Simulated values replace real ones and are flagged as demo."""
        t = time.monotonic()
        if self.sim_start is None:
            return {k: v for k, (v, at) in self.values.items() if t - at < STALE_S}
        pos = self._sim_pos()
        i = min(int(pos), len(SIM["fatigue"]) - 2)
        cur = {k: row[i] + (row[i + 1] - row[i]) * (pos - i) for k, row in SIM.items()}
        f = cur["fatigue"]
        cur.update(blink_ms=202 + 0.57 * f, perclos=0.05 * f, blinks_min=14 + 0.08 * f)
        cur["breath_wave"] = [0.7 * math.sin(2 * math.pi * (t - 30 + j * 0.1) * 12 / 60)
                              + 0.06 * math.sin(2 * math.pi * (t - 30 + j * 0.1) * 0.9) for j in range(301)]
        return cur

    def measure(self, body: dict):
        clean = {}
        for key in SENSORS:
            if key != "breath_wave" and body.get(key) is not None:
                value = float(body[key])
                if not math.isfinite(value):
                    raise ValueError(f"{key} is not a finite number")
                clean[key] = min(UPPER.get(key, 100.0), max(0.0, value))
        if body.get("breath_wave") is not None:
            wave = [float(x) for x in body["breath_wave"]][-3000:]
            if not all(map(math.isfinite, wave)):
                raise ValueError("breath_wave contains a non-finite number")
            clean["breath_wave"] = wave
        with self.lock:
            t = time.monotonic()
            for name in self.notes:
                if f"{name}_note" in body:
                    self.notes[name] = (str(body[f"{name}_note"])[:40], t)
            if body.get("simulated"):
                self.fake_at = t
            for key, value in clean.items():
                self.values[key] = (value, t)
            if self.window is not None:
                for key in MEASURED:
                    if key in clean:
                        self.window["samples"].setdefault(key, []).append((t, clean[key]))

    def set_rating(self, kss: int):
        """Taken before the first measurement, never after a value has been shown."""
        with self.lock:
            if 1 <= kss <= 9 and self.kss is None:
                self.kss = kss

    def begin_check(self, exercise: bool = False):
        with self.lock:
            if self.window is None and self.sim_start is None:
                self.window = {"exercise": exercise, "time": self.now(), "t0": time.monotonic(), "samples": {}}

    def cancel_exercise(self):
        with self.lock:
            if self.window is not None and self.window["exercise"]:
                self.window = None

    def tick(self):
        with self.lock:
            if self.sim_start is not None:
                pos = self._sim_pos()
                while len(self.points) < len(SIM["fatigue"]) and pos >= len(self.points):
                    i = len(self.points)
                    self._add_point(SIM_START + i * CHECK_EVERY, {k: float(row[i]) for k, row in SIM.items()})
                return
            if self.exercise_at is not None and time.monotonic() - self.exercise_at > 360:
                self.exercise(False)    # page was closed during an exercise
            due = self.next_check()
            if self.window is None and self.exercise_at is None and due is not None and self.now() >= due:
                self.begin_check()
                self.window["time"] = max(due, self.now() - timedelta(minutes=5))
            w = self.window
            if w is None or time.monotonic() - w["t0"] < (START_S if w["exercise"] else CHECK_S):
                return
            recent = {k: [v for at, v in s if time.monotonic() - at <= SAMPLE_S] for k, s in w["samples"].items()}
            values = {k: sum(v) / len(v) for k, v in recent.items() if v}
            if planner.level(values) is not None:       # otherwise keep waiting for the camera
                self.window = None
                self._add_point(w["time"], values, w["exercise"])
                self.started = True
                self._sync_clock()

    def _save_point(self, values: dict, exercise: bool):
        """Write a real measurement where fatigue_summary.py and the energy curve will find it.

        Only on the real clock, and never for demo or made-up data: a simulated day carries a made-up
        date, and saving that would quietly poison the person's own curve.
        """
        if not REAL_CLOCK or self.sim_start is not None:
            return
        if self.fake_at is not None and time.monotonic() - self.fake_at < STALE_S:
            return
        if not values.get("blink_count"):
            return                                  # no eye measurement: nothing to compare later
        record = {
            "utc": datetime.now(timezone.utc).isoformat(), "kind": "work_check", "person": PERSON,
            "label": "dashboard, start measurement" if exercise else "dashboard, check",
            "self_rating_kss": self.kss,
            "eyes": {"energy_value": 100 - values["fatigue"] if "fatigue" in values else None,
                     "blink_count": int(values["blink_count"]),
                     "mean_blink_duration_ms": values.get("blink_ms"),
                     "perclos_without_blinks": (values["perclos"] / 100) if "perclos" in values else None,
                     "blinks_per_minute": values.get("blinks_min"), "reading_given": True},
            "breathing_check": {"natural_breaths_per_minute": values.get("breath_rpm")},
            "notes": ["Measured through the dashboard; the analysis rules are the ones in tools/.",
                      "The self-rating was given once, before the first measurement.",
                      "No picture, no video and no raw audio is saved."]}
        try:
            SAVE_DIR.mkdir(parents=True, exist_ok=True)
            stem = "check-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            (SAVE_DIR / (stem + ".json")).write_text(json.dumps(record, indent=2), encoding="utf-8")
            print(f"Bewaard: {stem}.json" + ("" if self.kss else "  (geen zelfinschatting)"), flush=True)
        except OSError as e:
            print("opslaan mislukt:", e, flush=True)

    def _add_point(self, at: datetime, values: dict, exercise: bool = False):
        self.points.append({"time": at, "level": planner.level(values), "exercise": exercise, **values})
        self._save_point(values, exercise)
        m = {k: values[k] for k in ("fatigue", "battery") if k in values}
        if not m:
            return
        if not planner.is_tired(m):
            if m.get("fatigue", 0) < planner.FATIGUE_LIMIT - 15 and m.get("battery", 100) > planner.BATTERY_LIMIT + 15:
                self.armed = True       # recovered: a next dip may replan again
            return
        if self.armed and planner.level(values) <= self.points[0]["level"] - MIN_DROP:
            self.armed = False
            threading.Thread(target=self._replan, daemon=True,
                             args=(self.run, m, self.agenda, self.now(), self.sim_start is not None)).start()

    def _replan(self, run, m, agenda, at, demo):
        out = planner.on_measurement(USER, m, agenda, at, self.profile)   # loaded at start: no waiting for wifi
        with self.lock:
            if run is not self.run:
                return
            self.agenda, self.message, self.replanned = out["agenda"], out["message"], True
        if LEARN and not demo and coere.ENABLED:
            text = planner.event_text({k: round(v) for k, v in m.items()}, at)
            print("-> Coere:", text, flush=True)        # nothing leaves without being shown here
            coere.add_event(USER, text)

    def snapshot(self) -> dict:
        def iso(t):
            return t.isoformat(timespec="minutes") if t else None
        with self.lock:
            cur, demo, at = self._current(), self.sim_start is not None, self.now()
            live = {SENSORS[k] for k in cur}
            levels = [(p["time"], p["level"]) for p in self.points if p["level"] is not None]
            return {
                **{k: cur.get(k) for k in SENSORS},
                "baseline_rpm": self.points[0].get("breath_rpm") if self.points else None,
                "fake": self.fake_at is not None and time.monotonic() - self.fake_at < STALE_S,
                "notes": {k: v if time.monotonic() - t < STALE_S else "" for k, (v, t) in self.notes.items()},
                "demo": demo, "camera": "camera" in live, "sonar": "sonar" in live,
                "speed": 1 if demo else SPEED,
                "replanned": self.replanned, "message": self.message,
                "now": iso(at), "next_day": planner._next_workday(at).date().isoformat(),
                "profile": {k: self.profile[k] for k in self.profile["known"]},
                # Where the pattern came from, so the page never implies a cloud knows you when it does not.
                "profile_source": self.profile.get("source", {"local": [], "coere": []}),
                "coere": coere.status(),
                "limits": {"fatigue": planner.FATIGUE_LIMIT, "level": planner.LEVEL_LIMIT},
                "kss": self.kss,
                "needs_rating": self.kss is None and not self.points and not demo,
                "measuring": self.window is not None,
                "waiting": self.window is not None and not self.window["samples"],
                "next_check": iso(self.next_check()),
                "points": [{"time": iso(p["time"]), "level": p["level"], "exercise": p["exercise"],
                            "breath_rpm": p.get("breath_rpm")} for p in self.points if p["level"] is not None],
                "suggest": planner.suggest(self.points),
                "forecast": [{"time": iso(t), "level": v} for t, v in planner.forecast(levels, self.profile)],
                "agenda": [{**b, "start": iso(b["start"]), "end": iso(b["end"])} for b in self.agenda],
            }


STATE = State()


def ticker():
    while True:
        try:
            STATE.tick()
        except Exception as e:  # noqa: BLE001 - keep the dashboard alive during a demo
            print("tick:", repr(e), flush=True)
        time.sleep(0.1)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, kind: str = "application/json"):
        self.send_response(code)
        # charset belongs on text only; an image labelled utf-8 is wrong even if browsers forgive it
        text = kind.startswith("text/") or kind == "application/json"
        self.send_header("Content-Type", f"{kind}; charset=utf-8" if text else kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data: dict):
        self._send(code, json.dumps(data).encode())

    def do_GET(self):
        if self.path == "/":
            self._send(200, PAGE.read_bytes(), "text/html")
        elif self.path == "/panel":
            self._send(200, PANEL.read_bytes(), "text/html")
        elif self.path == "/logo.png":
            self._send(200, LOGO.read_bytes(), "image/png")
        elif self.path == "/state":
            self._json(200, STATE.snapshot())
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        # Requiring JSON keeps other websites in the browser from posting here.
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._json(415, {"error": "use Content-Type: application/json"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if self.path == "/measure":
                STATE.measure(body)
            elif self.path == "/simulate":
                STATE.simulate()
            elif self.path == "/rating":
                STATE.set_rating(int(body.get("kss")))
            elif self.path == "/check":
                STATE.begin_check(bool(body.get("exercise")))
            elif self.path == "/exercise":
                STATE.exercise(bool(body.get("on")))
            elif self.path == "/cancel":
                STATE.cancel_exercise()
            elif self.path == "/reset":
                STATE.reset()
            else:
                return self._json(404, {"error": "not found"})
        except (ValueError, TypeError, AttributeError) as e:
            return self._json(400, {"error": str(e)})
        self._json(200, {"ok": True})

    def log_message(self, *args):
        pass


def local_profile() -> dict:
    """The person's peak, dip and break worked out on this laptop, from their own measurements.

    This is the profile the app runs on. It needs no network and no account, so the dashboard is
    never waiting on a cloud service to know who it is talking to.
    """
    try:
        sys.path.insert(0, str(TOOLS.resolve()))
        import agenda
        import energy_curve
        import fatigue_summary
        setup = agenda.settings_for(agenda.load(), PERSON)
        measurements = energy_curve.measurements_from(fatigue_summary.sessions(PERSON))
        profile = energy_curve.local_profile(
            measurements, energy_curve.hours(setup['wake']), setup['chronotype'],
            energy_curve.hours(setup['day_start']), energy_curve.hours(setup['day_end']))
        print(f"Eigen profiel: {len(measurements)} meting(en), "
              + (", ".join(profile["known"]) or "nog geen eigen patroon, standaardvorm"), flush=True)
        return profile
    except Exception as e:  # noqa: BLE001 - the dashboard must start without the measuring tools
        print(f"Eigen profiel niet beschikbaar ({e}); standaardvorm.", flush=True)
        return {}


def start_profile():
    """Local profile at once; Coere, if it is switched on, only fills the gaps afterwards."""
    mine = local_profile()
    STATE.profile = planner.load_profile(USER, mine)
    print("Coere:", coere.status(), flush=True)
    if not coere.ENABLED:
        return
    for _ in range(4):                      # a few quiet tries, then give up: the app works without it
        merged = planner.load_profile(USER, mine)
        if merged["source"]["coere"]:
            STATE.profile = merged
            print("Coere vulde aan:", ", ".join(merged["source"]["coere"]), flush=True)
            return
        time.sleep(15)
    print("Coere gaf niets terug; verder op het eigen profiel.", flush=True)


if __name__ == "__main__":
    if "--coere" in sys.argv:
        coere.enable(True)
    threading.Thread(target=start_profile, daemon=True).start()
    threading.Thread(target=ticker, daemon=True).start()
    print(f"Dashboard: http://localhost:{PORT}   (Ctrl+C stopt)", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
