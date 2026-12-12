"""The recorded eyes (tools/trailer_eyes.py) with a slow-breathing recording growing beside them.

    .venv/Scripts/python.exe blender/eyes_and_breath.py trailer-footage/20261212-151847 [--lang en]

The pictures and outlines come straight from that film. The eye line is worked out again from its camera file with
the same rules. The breathing is a real recording too, but from another moment: the voice-over
has to say that, because the picture does not.
Writes blender/live/ogen-adem-nl.mp4 (or -en).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.signal import butter, sosfiltfilt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import trailer_eyes as te                                                      # noqa: E402
from eye_analysis import ALERT_BLINK_MS, DROWSY_BLINK_MS, MIN_BLINKS            # noqa: E402
from acoustic_breath_trial import feature_traces                               # noqa: E402

SESSION, BLOCK = 'guided-20261212T131708Z', 2            # paced at 8.5 a minute: the clearest of the slow blocks
WORDS = {
    'nl': {'title': 'OOGMETING', 'blinks': 'KNIPPERINGEN', 'eyes': 'OGEN OPEN', 'breath': 'ADEMHALING', 'unit': 'PER MINUUT',
           'double': 'dubbel', 'awake': 'WAKKER', 'sleepy': 'SLAPERIG',
           'source': 'WAKKER 202 MS, SLAPERIG 259 MS: CAFFIER E.A. 2003'},
    'en': {'title': 'EYE MEASUREMENT', 'blinks': 'BLINKS', 'eyes': 'EYES OPEN', 'breath': 'BREATHING', 'unit': 'PER MINUTE',
           'double': 'double', 'awake': 'AWAKE', 'sleepy': 'SLEEPY',
           'source': 'AWAKE 202 MS, SLEEPY 259 MS: CAFFIER ET AL. 2003'},
}
EYE_BOX, BREATH_BOX = (70, 806, 1010, 196), (1140, 806, 710, 196)
EYE_SPAN, BREATH_SPAN = 10.0, 20.0                       # seconds visible


def breathing():
    folder = ROOT / 'experiments' / 'guided'
    report = json.loads((folder / f'{SESSION}.json').read_text(encoding='utf-8'))
    b, data = report['blocks'][BLOCK], np.load(folder / f'{SESSION}-features.npz')
    t = data['time_s']
    use = (t >= b['analysis_start_s']) & (t < b['analysis_end_s'])
    lag = int(round(1200 / b['estimated_breaths_per_minute']))
    sos, best = butter(2, (0.1, 0.6), 'bandpass', fs=20, output='sos'), None
    for name, v in feature_traces(data[f"iq_{report['analysed_carrier_hz']}"][use]).items():
        y = sosfiltfilt(sos, np.asarray(v, float) - np.mean(v))
        score = np.corrcoef(y[:-lag], y[lag:])[0, 1]                           # of the five signals, show the steadiest
        if best is None or score > best[0]:
            best = (score, name, y / np.percentile(abs(y), 97))
    print(f"breathing: {SESSION} block {BLOCK + 1}, shown {b['breaths_per_minute']}, measured {b['estimated_breaths_per_minute']:.1f}, "
          f"{b['features_agreeing']} of 5 agree, signal {best[1]}")
    return t[use] - t[use][0], best[2], b


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('folder', type=Path)
    p.add_argument('--lang', choices=list(WORDS), default='nl')
    a = p.parse_args()
    words = WORDS[a.lang]
    number = lambda v: f'{v:.1f}'.replace('.', ',') if a.lang == 'nl' else f'{v:.1f}'
    cache = a.folder / 'track.npz'
    times = np.array(json.loads((a.folder / 'times.json').read_text()))
    if cache.exists():
        points = np.load(cache)['points']
    else:
        points, _ = te.track(a.folder)
        np.savez_compressed(cache, points=points)
    n = min(len(points), len(times))
    times = times[:n]
    openness, events, _ = te.measure(points[:n], times)
    bt, by, block = breathing()
    pen = te.Pen()
    film = cv2.VideoCapture(str(a.folder / 'eyes-trailer.mp4'))
    out = ROOT / 'blender' / 'live' / f'ogen-adem-{a.lang}.mp4'
    out.parent.mkdir(exist_ok=True)
    encoder = subprocess.Popen([str(te.FFMPEG), '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', '1920x1080',
                                '-r', '30', '-i', '-', '-c:v', 'libx264', '-crf', '14', '-preset', 'medium', '-pix_fmt', 'yuv420p',
                                '-movflags', '+faststart', str(out)], stdin=subprocess.PIPE)
    frame_no, shown = 0, None
    while True:
        ok, img = film.read()
        now = frame_no / 30
        if not ok or now > bt[-1]:
            break
        frame_no += 1
        img[:112], img[738:] = te.BG, te.BG                                    # new lettering and a new bottom row
        pen.text(img, 70, 44, words['title'], 44, te.BONE, 'SemiBold Condensed')
        cv2.line(img, (72, 104), (150, 104), te.BRASS, 3, cv2.LINE_AA)
        done = [e for e in events if e['at_s'] + e['duration_ms'] / 1000 <= now]
        pen.text(img, 1850, 44, f"{words['blinks']} {len(done)}", 44, te.BONE, 'SemiBold Condensed', 'r')

        x, y, w, h = EYE_BOX
        pen.text(img, x, y - 52, words['eyes'], 34, te.BONE)
        # the average so far (the app's own: blinks under half a second) between the published awake and sleepy values
        short = [e['duration_ms'] for e in done if e['duration_ms'] < 500 and not e.get('double')]
        s0, s1, sy = 520, 900, y - 24
        pen.text(img, s0 - 18, y - 46, words['awake'], 26, te.MUTED, anchor='r')
        pen.text(img, s1 + 18, y - 46, words['sleepy'], 26, te.MUTED)
        cv2.line(img, (s0, sy), (s1, sy), te.STEEL, 3, cv2.LINE_AA)
        for end_x in (s0, s1):
            cv2.line(img, (end_x, sy - 9), (end_x, sy + 9), te.STEEL, 3, cv2.LINE_AA)
        if len(short) >= MIN_BLINKS:
            target = s0 + (s1 - s0) * np.clip((np.mean(short) - ALERT_BLINK_MS) / (DROWSY_BLINK_MS - ALERT_BLINK_MS), 0, 1)
            shown = target if shown is None else shown + 0.12 * (target - shown)
            cv2.circle(img, (int(shown), sy), 10, te.BRASS, -1, cv2.LINE_AA)
            pen.text(img, shown, y - 64, f'{np.mean(short):.0f} ms', 28, te.BONE, 'SemiBold Condensed', 'm', False)
        cv2.rectangle(img, (x, y), (x + w, y + h), te.FACE, -1)
        cv2.line(img, (x, y + h), (x + w, y + h), te.STEEL, 2, cv2.LINE_AA)
        gx = lambda t: x + w * (t - (now - EYE_SPAN)) / EYE_SPAN
        gy = lambda v: y + h - 12 - (h - 58) * np.clip(v, -0.05, 1.12)
        end = -1e9
        for e in done:
            left, right = gx(e['at_s']), gx(e['at_s'] + e['half_closed_ms'] / 1000)
            if left > x:
                cv2.rectangle(img, (int(left) - 3, y + 44), (int(right) + 3, y + h - 2), te.DIM, -1)
                if left > x + 60 and (left + right) / 2 - 52 > end:
                    pen.text(img, (left + right) / 2, y + 4, words['double'] if e.get('double') else f"{e['duration_ms']:.0f} ms", 32,
                             te.BONE, 'SemiBold Condensed', 'm', False)
                    end = (left + right) / 2 + 52
        seen = (times >= max(now - EYE_SPAN, 0)) & (times <= now) & np.isfinite(openness)
        if seen.sum() > 1:
            te.outline(img, np.stack([gx(times[seen]), gy(openness[seen])], axis=1), te.BRASS, 4, False)
            cv2.circle(img, (int(gx(times[seen][-1])), int(gy(openness[seen][-1]))), 9, te.BONE, -1, cv2.LINE_AA)

        x2, y2, w2, h2 = BREATH_BOX
        pen.text(img, x2, y2 - 52, words['breath'], 34, te.BONE)
        pen.text(img, x2 + w2, y2 - 58, f"{number(block['estimated_breaths_per_minute'])} {words['unit']}", 40, te.BRASS,
                 'SemiBold Condensed', 'r')
        cv2.rectangle(img, (x2, y2), (x2 + w2, y2 + h2), te.FACE, -1)
        cv2.line(img, (x2, y2 + h2 // 2), (x2 + w2, y2 + h2 // 2), te.LINE, 1, cv2.LINE_AA)
        cv2.line(img, (x2, y2 + h2), (x2 + w2, y2 + h2), te.STEEL, 2, cv2.LINE_AA)
        seen = (bt >= max(now - BREATH_SPAN, 0)) & (bt <= now)
        if seen.sum() > 1:
            px = x2 + w2 * (bt[seen] - (now - BREATH_SPAN)) / BREATH_SPAN
            py = y2 + h2 / 2 - (h2 / 2 - 18) * np.clip(by[seen], -1.15, 1.15)
            te.outline(img, np.stack([px, py], axis=1), te.BRASS, 4, False)
            cv2.circle(img, (int(px[-1]), int(py[-1])), 9, te.BONE, -1, cv2.LINE_AA)
        pen.text(img, 70, 1018, words['source'], 26, te.MUTED)
        encoder.stdin.write(img.tobytes())
    encoder.stdin.close()
    if encoder.wait():
        raise SystemExit('ffmpeg could not write the film.')
    single = [e['duration_ms'] for e in events if not e.get('double')]
    print(f'eyes: {len(events)} blinks, middle value {np.median(single):.0f} ms, at', [round(e['at_s'], 1) for e in events])
    print(f'FILM: {out}  {frame_no / 30:.1f} s')


if __name__ == '__main__':
    main()
