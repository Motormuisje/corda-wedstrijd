"""Film yourself while the app's own eye recognition runs, for the explainer film.

The camera stays OFF until you press the space bar in the window. Then it counts down five seconds, films for
about a minute and switches the camera off. Esc stops at any moment.

    .venv/Scripts/python.exe blender/film_eyes.py voor       before the Red Bull (also used for the eye shot)
    .venv/Scripts/python.exe blender/film_eyes.py na         the same, half an hour or more afterwards

The app never keeps a picture. This does, because it is for the film: blender/live/, which stays out of git.
The points drawn are exactly what the recognition returned for that picture, and the numbers come from the app's
own rules (tools/eye_analysis.py), unchanged.
"""
import argparse
import json
import sys
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
LIVE = HERE / 'live'
sys.path.insert(0, str(HERE.parent / 'tools'))
from eye_analysis import analyse_eyes, eye_aspect_ratio                        # noqa: E402
from eye_minute import LEFT_EYE, RIGHT_EYE, make_landmarker                    # noqa: E402

BG, BRASS, BONE, MUTED, ALERT = (11, 13, 14), (78, 166, 218), (205, 225, 233), (127, 146, 154), (58, 112, 229)
WINDOW, LEAD_S = 'OME - oogopname', 5.0


def points_in(landmarker, frame):
    import mediapipe as mp
    rgb = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    found = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)).face_landmarks
    if not found:
        return None
    h, w = frame.shape[:2]
    return np.array([(p.x * w, p.y * h) for p in found[0]], dtype=np.float32)


def draw_points(img, pts, scale=1.0, mesh=True):
    """Every point the recognition found, faint; the six per eye that the app uses, bright, with their measured lines."""
    px = lambda p: (int(round(p[0] * 16)), int(round(p[1] * 16)))              # cv2 draws at 1/16 pixel
    size = lambda r: max(1, int(round(r * scale * 16)))
    thick = max(1, int(round(1.6 * scale)))
    if mesh:
        under = img.copy()
        for p in pts:
            cv2.circle(under, px(p), size(1.3), BRASS, -1, cv2.LINE_AA, 4)
        cv2.addWeighted(under, 0.6, img, 0.4, 0, img)
    for eye in (LEFT_EYE, RIGHT_EYE):
        p = pts[eye]
        for a, b in ((0, 3), (1, 5), (2, 4)):
            cv2.line(img, px(p[a]), px(p[b]), ALERT if a else BRASS, thick, cv2.LINE_AA, 4)
        for q in p:
            cv2.circle(img, px(q), size(3.2), ALERT, -1, cv2.LINE_AA, 4)


def words(img, body, x, y, size=0.7, colour=BONE, thick=1):
    cv2.putText(img, body, (x, y), cv2.FONT_HERSHEY_DUPLEX, size, colour, thick, cv2.LINE_AA)


def waiting_screen(tag, seconds):
    img = np.full((720, 1280, 3), BG, np.uint8)
    words(img, 'OOGOPNAME VOOR DE FILM' + (' - NA DE RED BULL' if tag == 'na' else ''), 80, 120, 1.2, BRASS, 2)
    for i, row in enumerate(('De camera is nu UIT.', '', 'Ga recht voor de laptop zitten, gezicht goed verlicht.',
                             'Kijk naar het scherm en knipper gewoon.',
                             f'Na de start: 5 seconden aftellen, dan {seconds:.0f} seconden filmen.', '',
                             'De film wordt op deze laptop bewaard, in blender/live.')):
        words(img, row, 80, 210 + 48 * i, 0.8)
    words(img, 'SPATIE = camera aan en starten        ESC = sluiten', 80, 640, 0.9, ALERT, 2)
    return img


def open_source(args):
    if args.source:
        return cv2.VideoCapture(args.source)
    cap = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print('De camera gaat niet open. Gebruikt een ander programma ze? Sluit dat en probeer opnieuw.')
        raise SystemExit(1)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 30)
    return cap


def film(args):
    LIVE.mkdir(exist_ok=True)
    landmarker = make_landmarker()                                             # loaded first, so the camera is on for less time
    if not args.source:                                                        # tests on a file stay invisible
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(WINDOW, 1152, 648)
        while True:
            cv2.imshow(WINDOW, waiting_screen(args.tag, args.seconds))
            k = cv2.waitKey(50) & 0xFF
            if k == 32:
                break
            if k == 27 or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                return None
    cap = open_source(args)
    raw = LIVE / f'ruw-{args.tag}.mp4'
    writer, times, marks, ears, live, stopped, failures = None, [], [], [], deque(maxlen=240), False, 0
    begin = time.perf_counter() + (0 if args.source else LEAD_S)
    try:
        while True:
            ok, frame = cap.read()
            now = time.perf_counter()
            if not ok:
                failures += 1
                if args.source or failures > 60:
                    break
                continue
            failures = 0
            if args.source:
                now = begin + len(times) / 30
            t = now - begin
            if t >= args.seconds:
                break
            pts = points_in(landmarker, frame)
            ear = float('nan') if pts is None else (eye_aspect_ratio(pts[LEFT_EYE]) + eye_aspect_ratio(pts[RIGHT_EYE])) / 2
            if t >= 0:
                if writer is None:
                    writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*'mp4v'), 30, (frame.shape[1], frame.shape[0]))
                writer.write(frame)
                times.append(t)
                marks.append(pts if pts is not None else np.full((478, 2), np.nan, np.float32))
                ears.append(ear)
            live.append(ear)
            if args.source:
                continue
            view = frame.copy()                                                # what you see: points and a growing line
            if pts is not None:
                draw_points(view, pts)
            view = cv2.flip(view, 1)
            h, w = view.shape[:2]
            view[h - 150:] = (view[h - 150:] * 0.35).astype(np.uint8)
            run = [(int(w * i / 239), int(h - 15 - 120 * min(1.0, v / 0.45))) for i, v in enumerate(live) if np.isfinite(v)]
            if len(run) > 1:
                cv2.polylines(view, [np.array(run)], False, BRASS, 2, cv2.LINE_AA)
            if t < 0:
                words(view, f'{int(-t) + 1}', w // 2 - 30, h // 2, 4, ALERT, 6)
            else:
                cv2.circle(view, (40, 40), 12, (60, 60, 230), -1, cv2.LINE_AA)
                words(view, f'OPNAME  nog {args.seconds - t:.0f} s     ESC = stoppen', 64, 48, 0.8)
            if pts is None:
                words(view, 'Geen gezicht gevonden', 64, 92, 0.9, ALERT, 2)
            cv2.imshow(WINDOW, view)
            if cv2.waitKey(1) & 0xFF == 27:
                stopped = True
                break
    finally:
        cap.release()                                                          # camera off
        if writer:
            writer.release()
        if not args.source:
            cv2.destroyAllWindows()
    if stopped or len(times) < 60:
        raw.unlink(missing_ok=True)
        print(f'Gestopt na {len(times)} beelden (Esc: {stopped}, camerafouten: {failures}), niets bewaard.')
        return None
    np.savez_compressed(LIVE / f'punten-{args.tag}.npz', time_s=np.array(times), points=np.array(marks), ear=np.array(ears))
    return args.tag


def finish(tag, shot_s=8.0):
    """The app's own reading of the take, plus the close-up with the points drawn in, at a steady 30 a second."""
    z = np.load(LIVE / f'punten-{tag}.npz')
    t, pts, ear = z['time_s'], z['points'], z['ear']
    r = analyse_eyes(t, ear)
    out = {'tag': tag, 'recorded': time.strftime('%Y-%m-%d %H:%M', time.localtime((LIVE / f'ruw-{tag}.mp4').stat().st_mtime)),
           'reading_given': r['reading_given'], 'problems': r['problems'], 'frames_per_second': r['frames_per_second'],
           'blink_ms': r.get('mean_blink_duration_ms'), 'blinks_per_minute': r.get('blinks_per_minute'),
           'energy': r.get('energy_value')}
    # the liveliest stretch: 2 or 3 blinks, none of them on the edge, face found throughout
    at = [b['at_s'] for b in r.get('blinks', [])]
    best, start = -1.0, 0.0
    for s in np.arange(0.5, max(0.6, t[-1] - shot_s), 0.25):
        inside = [a for a in at if s + 0.8 < a < s + shot_s - 1.0]
        edge = any(abs(a - s) < 0.4 or abs(a - s - shot_s) < 0.4 for a in at)
        seen = np.isfinite(ear[(t >= s) & (t <= s + shot_s)]).mean()
        score = min(len(inside), 3) - edge - 5 * (1 - seen)
        if score > best:
            best, start = score, float(s)
    levels = (r.get('closed_level', np.nanmin(ear)), r.get('open_level', np.nanmedian(ear)))
    use = np.where((t >= start) & (t <= start + shot_s + 0.1))[0]
    out['shot'] = {'start_s': start, 'time_s': [round(float(t[i] - start), 3) for i in use],
                   'openness': [None if not np.isfinite(ear[i]) else round(float((ear[i] - levels[0]) / (levels[1] - levels[0])), 3)
                                for i in use]}
    # a still close-up round both eyes, so the picture does not swim
    mid = np.nanmedian(pts[use][:, LEFT_EYE + RIGHT_EYE].reshape(-1, 2), axis=0)
    eyes = np.nanmedian(pts[use], axis=0)
    span = float(np.linalg.norm(eyes[33] - eyes[263]))
    clip = cv2.VideoCapture(str(LIVE / f'ruw-{tag}.mp4'))
    W, H, size = clip.get(3), clip.get(4), (1200, 1020)
    half_w = min(span * 0.80, W / 2, H / 2 * size[0] / size[1])
    half_h = half_w * size[1] / size[0]
    cx, cy = np.clip(mid[0], half_w, W - half_w), np.clip(mid[1] + half_h * 0.05, half_h, H - half_h)
    zoom = size[0] / (2 * half_w)
    warp = np.array([[zoom, 0, size[0] / 2 - cx * zoom], [0, zoom, size[1] / 2 - cy * zoom]])
    writer = cv2.VideoWriter(str(LIVE / f'ogen-{tag}.mp4'), cv2.VideoWriter_fourcc(*'mp4v'), 30, size)
    k, held, pictures = int(use[0]), None, int(shot_s * 30)
    clip.set(cv2.CAP_PROP_POS_FRAMES, k)
    for n in range(pictures):
        while k < len(t) and (held is None or t[k] <= start + n / 30):
            ok, frame = clip.read()
            if not ok:
                break
            held = cv2.warpAffine(frame, warp, size, flags=cv2.INTER_CUBIC)
            if np.isfinite(pts[k]).all():
                draw_points(held, pts[k] @ warp[:, :2].T + warp[:, 2], 2.4)
            k += 1
        writer.write(held)
    writer.release()
    (LIVE / f'meting-{tag}.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(f"{tag}: {r['frames_per_second']:.0f} beelden/s, meting {'ja' if out['reading_given'] else 'nee: ' + '; '.join(out['problems'])}, "
          f"knippering {out['blink_ms'] and round(out['blink_ms'])} ms, energie {out['energy'] and round(out['energy'])}, "
          f"filmstuk vanaf {start:.1f} s met {len([a for a in at if start < a < start + shot_s])} knipperingen")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('tag', choices=['voor', 'na', 'test'])
    p.add_argument('--seconds', type=float, default=62.0)
    p.add_argument('--camera', type=int, default=0)
    p.add_argument('--source', help=argparse.SUPPRESS)                          # a file instead of the camera, for testing
    args = p.parse_args()
    if film(args):
        finish(args.tag)


if __name__ == '__main__':
    main()
