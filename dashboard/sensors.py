"""Connects Anas's sonar and eye measurements (repo corda-wedstrijd) to the dashboard. Start server.py first.

    python sensors.py                  camera + sonar, until Ctrl+C
    python sensors.py --only breath    sonar only          --only eyes    camera only
    python sensors.py --dry-run        no camera, no sound: made-up signals, shown as "Demodata"
    python sensors.py --tools PATH     folder with live_meter.py (default: ../corda-wedstrijd/tools)

Needs the packages from Anas's requirements.txt, so run it with his .venv.
Analysis rules are Anas's, unchanged. No pictures and no audio are stored or sent; only numbers go to localhost.
"""
import argparse
import json
import queue
import subprocess
import sys
import time
import urllib.request
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = "http://localhost:8000/measure"       # replaced from --port in main()
EYE_WINDOW_S = 60           # Anas's eye value is defined over about one minute, and needs at least 50 s
WAVE_S = 30


def post(body, fake=False):
    if fake:
        body["simulated"] = True
    try:
        urllib.request.urlopen(urllib.request.Request(
            URL, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=1).read()
    except OSError:
        pass                # dashboard restarting: keep measuring


def run_breath(args):
    import live_meter as lm
    import speaker_volume
    meter = lm.Meter(capacity_s=4 * 3600)
    source = lm.Synthetic() if args.dry_run else lm.Engine()

    def loop():
        source.start()
        print("Sonar aan. Zit dicht bij het scherm en stil.", flush=True)
        next_analysis = next_post = 0.0
        try:
            while True:
                try:
                    meter.feed(source.queue.get(timeout=0.2))
                    while True:
                        meter.feed(source.queue.get_nowait())
                except queue.Empty:
                    pass
                now = time.monotonic()
                if now >= next_analysis:
                    next_analysis = now + 1
                    m = meter.analyse()
                    if m:
                        body = {}
                        if meter.elapsed < lm.FIRST_S:
                            body["sonar_note"] = f"Sonar nog {int(lm.FIRST_S - meter.elapsed) + 1} s"
                        elif not m["tone_ok"]:
                            body["sonar_note"] = "Sonar te zwak, kom dichter"
                        elif m["reading"] and m["rate"] <= lm.SUSPECT_ABOVE:
                            body.update(breath_rpm=m["rate"], sonar_note="")      # confirmed readings only
                        else:
                            body["sonar_note"] = "Sonar zoekt ritme"
                        post(body, args.dry_run)
                if now >= next_post:
                    next_post = now + 0.2
                    trace = meter.trace()
                    if trace is not None:
                        wave = trace[1][-WAVE_S * 20:] / lm.TRACE_FULL_SCALE      # fixed scale, as on Anas's dial
                        post({"breath_wave": [round(float(v), 3) for v in wave]}, args.dry_run)
        finally:
            source.stop()

    if args.dry_run:
        loop()
    else:
        with speaker_volume.hold(args.volume):       # restores the old volume when this stops
            loop()


def send_eyes(samples, fake):
    from eye_analysis import MIN_SECONDS, analyse_eyes
    span = samples[-1][0] - samples[0][0]
    if span < MIN_SECONDS + 1:
        return post({"camera_note": f"Camera nog {int(MIN_SECONDS + 1 - span) + 1} s"}, fake)
    r = analyse_eyes([s[0] for s in samples], [s[1] for s in samples])
    if not r["reading_given"]:
        why = " ".join(r["problems"])
        # Say the actual number: "too slow" alone cannot be acted on, and it decides whether the
        # answer is more light or a different camera mode (tools/camera_check.py).
        note = (f"Camera {r['frames_per_second']:.0f}/s, te traag (20 nodig)" if "slow" in why
                else f"Gezicht gezien in {100 * r['face_found_fraction']:.0f}% (80 nodig)" if "face" in why
                else "Camera: te weinig knippers")
        return post({"camera_note": note}, fake)
    body = {"fatigue": 100 - r["energy_value"], "perclos": 100 * r["perclos_without_blinks"],
            "blinks_min": r["blinks_per_minute"], "blink_count": r["blink_count"], "camera_note": ""}
    if r["mean_blink_duration_ms"] is not None:
        body["blink_ms"] = r["mean_blink_duration_ms"]
    post(body, fake)


def run_eyes(args):
    samples = deque()

    def add(t, ear):
        samples.append((t, ear))
        while samples[-1][0] - samples[0][0] > EYE_WINDOW_S:
            samples.popleft()

    if args.dry_run:
        import numpy as np
        from eye_analysis import synthetic_minute
        a, b = synthetic_minute("alert", 100), synthetic_minute("tired", 600)
        t, ear = np.concatenate([a[0], b[0] + a[0][-1] + 1 / 30]), np.concatenate([a[1], b[1]])
        start, i = time.monotonic(), 0
        while i < len(t):
            while i < len(t) and t[i] <= time.monotonic() - start:
                add(float(t[i]), float(ear[i])); i += 1
            if samples:
                send_eyes(list(samples), True)
            time.sleep(1)
        return

    import eye_minute as em
    landmarker = em.make_landmarker()
    cap = em.open_camera(args.camera)      # asks for MJPG: the usual reason a webcam cannot keep up
    print("Camera aan. Er worden geen beelden bewaard.", flush=True)
    try:
        begin, failures, next_send = time.perf_counter() + 3, 0, 0.0      # 3 s for the exposure to settle
        while failures < 60:
            ok, frame = cap.read()
            now = time.perf_counter()
            if not ok:
                failures += 1
                continue
            failures = 0
            if now < begin:
                continue
            left, right = em.eyes_in_frame(landmarker, frame)
            del frame
            add(now, (left + right) / 2)
            if now >= next_send:
                next_send = now + 1
                send_eyes(list(samples), False)
        raise RuntimeError("De camera geeft geen beelden meer.")
    finally:
        cap.release()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tools", type=Path, default=HERE.parent / "tools")
    p.add_argument("--only", choices=["breath", "eyes"])
    p.add_argument("--camera", type=int, default=0)
    p.add_argument("--volume", type=float, default=75.0)
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    global URL
    URL = f"http://localhost:{args.port}/measure"
    if not (args.tools / "live_meter.py").exists():
        p.error(f"live_meter.py niet gevonden in {args.tools}. Geef de map mee met --tools.")
    sys.path.insert(0, str(args.tools.resolve()))
    child = None
    try:
        if args.only == "eyes":
            return run_eyes(args)
        if args.only is None:       # camera in its own process, so it cannot disturb the sound
            child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--only", "eyes",
                                      "--tools", str(args.tools), "--camera", str(args.camera),
                                      "--port", str(args.port)]
                                     + (["--dry-run"] if args.dry_run else []))
        run_breath(args)
    except KeyboardInterrupt:
        print("Gestopt.")
    finally:
        if child is not None:
            child.terminate()       # also switches the camera off


if __name__ == "__main__":
    main()
