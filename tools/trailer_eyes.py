"""Trailer shot: the eyes being tracked, with live graphs of the blinks and how long each one took.

THIS IS THE ONLY TOOL HERE THAT SAVES VIDEO OF A FACE. It exists for the trailer, is started by the
person who is filmed, and writes to trailer-footage/, which git ignores (the repository is public).
The measuring tools still keep no pictures.

Everything drawn is measured from the recording itself: the outlines are the tracked points, the line
is the measured eye openness, and the blinks come from the same rules as the eye check
(eye_analysis.py). Nothing is made up or smoothed for looks. Blink times depend on the camera
(one picture is about 33 ms) and on its angle.

  trailer_eyes.py --camera 1 --exposure=-6      5 s to settle, 40 s recording, then the film is made
  trailer_eyes.py --remake FOLDER               make the film again from an earlier recording
"""
import argparse
import json
import queue
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import eye_analysis
import pacer_window as look
from eye_minute import LEFT_EYE, RIGHT_EYE, make_landmarker

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / 'trailer-footage'
FFMPEG = next((p for p in (ROOT.parent / 'safety VR' / 'tools' / 'ffmpeg' / 'ffmpeg.exe',) if p.exists()), 'ffmpeg')
RING_R = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
RING_L = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
IRIS_R, IRIS_L = [468, 469, 470, 471, 472], [473, 474, 475, 476, 477]
W, H, FPS = 1920, 1080, 30
SETTLE_S, SPAN_S = 5.0, 10.0
WAIT_FOR_FACE_S = 120.0         # time to aim the camera before giving up


def bgr(rgb):
    return tuple(int(v) for v in rgb[::-1])


def from_hex(text):
    return tuple(int(text[i:i + 2], 16) for i in (5, 3, 1))


BG, FACE, LINE, STEEL = bgr(look.BG), bgr(look.FACE), bgr(look.GUNMETAL), bgr(look.STEEL)
BRASS, DIM, BONE, MUTED = bgr(look.BRASS), bgr(look.BRASS_DIM), from_hex(look.BONE), from_hex(look.MUTED)


def face_finder():
    """Returns a function that says whether a face is in the picture."""
    import mediapipe as mp
    landmarker = make_landmarker()

    def look_for(frame):
        small = cv2.resize(frame, (960, 540), interpolation=cv2.INTER_AREA)
        rgb = np.ascontiguousarray(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
        return bool(landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)).face_landmarks)

    return look_for


# --- recording -------------------------------------------------------------------------------------
def record(folder, camera, exposure, gain, seconds):
    face_in = face_finder()
    cap = cv2.VideoCapture(camera, cv2.CAP_DSHOW)
    if not cap.isOpened():
        raise RuntimeError(f'Camera {camera} could not be opened. Is another program using it?')
    # The format has to come last: set earlier, the C920 falls back to YUY2, 5 per second in full HD.
    for prop, value in ((cv2.CAP_PROP_FRAME_WIDTH, 1920), (cv2.CAP_PROP_FRAME_HEIGHT, 1080), (cv2.CAP_PROP_FPS, 30),
                        (cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))):
        cap.set(prop, value)
    old_gain = cap.get(cv2.CAP_PROP_GAIN)
    if exposure is not None:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
        cap.set(cv2.CAP_PROP_EXPOSURE, exposure)
    if gain is not None:
        cap.set(cv2.CAP_PROP_GAIN, gain)
    jobs, times, stopped = queue.Queue(), [], False

    def write():
        writer = None
        while (frame := jobs.get()) is not None:
            if writer is None:
                writer = cv2.VideoWriter(str(folder / 'camera.avi'), cv2.VideoWriter_fourcc(*'MJPG'), 30,
                                         (frame.shape[1], frame.shape[0]))
                writer.set(cv2.VIDEOWRITER_PROP_QUALITY, 95)
            writer.write(frame)
        if writer is not None:
            writer.release()

    worker = threading.Thread(target=write)
    worker.start()
    title, begin, failures, arrivals = 'Trailer recording', time.perf_counter(), 0, []
    opened, seen_at, tries = begin, 0.0, 0
    try:
        while True:
            ok, frame = cap.read()
            now = time.perf_counter() - begin
            if not ok:
                failures += 1
                if failures > 60:
                    raise RuntimeError('The camera stopped delivering pictures.')
                continue
            if now >= SETTLE_S + seconds:
                break
            live = now >= SETTLE_S
            if arrivals or not live:                      # still counting down: wait for a face
                tries += 1
                if tries % 5 == 0 and face_in(frame):
                    seen_at = time.perf_counter()
                if time.perf_counter() - seen_at > 0.8:
                    if time.perf_counter() - opened > WAIT_FOR_FACE_S:
                        raise RuntimeError('No face came into view. Nothing was recorded.')
                    begin, now, live, arrivals = time.perf_counter(), 0.0, False, []
            if not live:
                arrivals.append(now)
            elif arrivals:                                # countdown over: is the camera fast enough?
                late = [a for a in arrivals if a > SETTLE_S - 2.5]
                rate = (len(late) - 1) / max(late[-1] - late[0], 1e-6) if len(late) > 2 else 0.0
                arrivals = []
                if rate < 27 and exposure is not None and exposure > -6:
                    exposure -= 1                         # shorter exposure, then count down once more
                    cap.set(cv2.CAP_PROP_EXPOSURE, exposure)
                    begin = time.perf_counter()
                    continue
                if rate < 25:
                    raise RuntimeError(f'The camera gives only {rate:.0f} pictures per second. Nothing was recorded.')
                print(f'Recording: {frame.shape[1]}x{frame.shape[0]} at {rate:.0f} per second, exposure {exposure}.', flush=True)
            if live:
                times.append(now - SETTLE_S)
                jobs.put(frame)
            if not live or len(times) % 2 == 0:
                small = cv2.resize(frame, (960, 540), interpolation=cv2.INTER_AREA)
                small = cv2.convertScaleAbs(small, alpha=1.0 if small.mean() > 70 else min(3.5, 70 / max(small.mean(), 1)))
                words = (f'RECORDING VIDEO   {SETTLE_S + seconds - now:.0f} s left   Esc stops, nothing kept' if live
                         else 'NO FACE IN VIEW   aim the camera at yourself, eyes at its height' if now == 0.0
                         else f'Starting in {SETTLE_S - now:.0f}   look at the camera, blink as usual')
                cv2.rectangle(small, (0, 0), (960, 44), BG, -1)
                cv2.putText(small, words, (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, BRASS if live else BONE, 1, cv2.LINE_AA)
                cv2.imshow(title, small)
            if cv2.waitKey(1) & 0xFF == 27:
                stopped = True
                break
    finally:
        if exposure is not None:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
        if gain is not None:
            cap.set(cv2.CAP_PROP_GAIN, old_gain)
        cap.release()
        cv2.destroyAllWindows()
        jobs.put(None)
        worker.join()
    return None if stopped else np.array(times)


# --- tracking --------------------------------------------------------------------------------------
def frames_of(folder):
    cap = cv2.VideoCapture(str(folder / 'camera.avi'))
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        yield frame
    cap.release()


def track(folder):
    """All face points per picture (NaN when no face), found after recording so no picture is skipped."""
    import mediapipe as mp
    landmarker, out, light = make_landmarker(), [], []
    for frame in frames_of(folder):
        light.append(frame.mean())
        rgb = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        found = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)).face_landmarks
        h, w = frame.shape[:2]
        out.append([(p.x * w, p.y * h) for p in found[0]] if found else np.full((478, 2), np.nan))
    return np.array(out, dtype=np.float32), float(np.mean(light))


def measure(points, times):
    ear = np.array([(eye_analysis.eye_aspect_ratio(p[LEFT_EYE]) + eye_analysis.eye_aspect_ratio(p[RIGHT_EYE])) / 2
                    if np.isfinite(p[0, 0]) else np.nan for p in points])
    eye_analysis.MIN_SECONDS = 20.0              # the blink rules are unchanged; only a shorter shot is allowed
    result = eye_analysis.analyse_eyes(times, ear)
    if 'open_level' not in result:
        raise RuntimeError('No usable eye signal: ' + '; '.join(result['problems']))
    openness = (ear - result['closed_level']) / (result['open_level'] - result['closed_level'])
    events = sorted(result['blinks'] + result['long_closures'], key=lambda e: e['at_s'])
    for a, b in zip(events, events[1:]):         # the eye did not fully open in between: no separate times exist
        if b['at_s'] < a['at_s'] + a['duration_ms'] / 1000:
            a['double'] = b['double'] = True
    return openness, events, result


# --- drawing ---------------------------------------------------------------------------------------
class Pen:
    """Text in the dial's lettering, rendered once per string."""

    def __init__(self):
        self.cache, self.fonts = {}, {}

    def text(self, img, x, y, content, size, colour=MUTED, weight='Light Condensed', anchor='l', gap=True):
        content = look.spaced(content) if gap else content
        key = (content, size, colour, weight)
        if key not in self.cache:
            if (size, weight) not in self.fonts:
                font = ImageFont.truetype(r'C:\Windows\Fonts\bahnschrift.ttf', size)
                font.set_variation_by_name(weight)
                self.fonts[size, weight] = font
            font = self.fonts[size, weight]
            x0, y0, x1, y1 = font.getbbox(content)
            mask = Image.new('L', (max(1, x1 + 2), max(1, int(size * 1.4))))
            ImageDraw.Draw(mask).text((0, 0), content, font=font, fill=255)
            self.cache[key] = np.asarray(mask, dtype=np.float32)[..., None] / 255
        mask = self.cache[key]
        h, w = mask.shape[:2]
        x = int(x - (w if anchor == 'r' else w / 2 if anchor == 'm' else 0))
        y = int(y)
        area = img[y:y + h, x:x + w]
        mask = mask[:area.shape[0], :area.shape[1]]
        area[:] = (area + (np.array(colour, np.float32) - area) * mask).astype(np.uint8)


def brackets(img, x0, y0, x1, y1, arm=26, colour=STEEL):
    for x, dx in ((x0, 1), (x1, -1)):
        for y, dy in ((y0, 1), (y1, -1)):
            cv2.line(img, (x, y), (x + dx * arm, y), colour, 2, cv2.LINE_AA)
            cv2.line(img, (x, y), (x, y + dy * arm), colour, 2, cv2.LINE_AA)


def outline(img, pts, colour, width, closed=True):
    cv2.polylines(img, [np.round(pts * 16).astype(np.int32)], closed, colour, width, cv2.LINE_AA, 4)


def view(frame, centre, width, size):
    """A piece of the picture around centre, scaled to size; returns it and the point transform."""
    w, h = size
    scale = w / width
    m = np.array([[scale, 0, w / 2 - scale * centre[0]], [0, scale, h / 2 - scale * centre[1]]], np.float32)
    out = cv2.warpAffine(frame, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=BG)
    return out, lambda p: p * scale + m[:, 2]


def render(folder, frames, points, times, openness, events, brightness, fps_measured):
    """Draws the film. The camera pictures only get a colour grade; the measuring used the originals."""
    pen = Pen()
    gain = float(np.clip(50 / max(brightness, 1), 0.8, 4.0))
    tone = np.clip(np.arange(256) / 255 * gain, 0, 1)
    table = (255 * (0.93 * tone ** 1.15)).astype(np.uint8)               # keeps detail in bright skin

    def grade(picture):
        picture = cv2.LUT(picture, table)
        grey = cv2.cvtColor(cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        muted = cv2.addWeighted(picture, 0.35, grey, 0.65, 0)            # less colour, then the dial's warmth
        return np.clip(muted * np.array([0.84, 0.95, 1.0], np.float32), 0, 255).astype(np.uint8)
    good = np.isfinite(points[:, 0, 0])
    idx = np.arange(len(points))
    steady = np.stack([np.interp(idx, idx[good], np.nanmean(points[good][:, ids], axis=1)[:, a])
                       for ids in (RING_R, RING_L) for a in (0, 1)], axis=1)
    k = np.ones(31) / 31
    pad = np.pad(steady, ((15, 15), (0, 0)), mode='edge')
    steady = np.stack([np.convolve(pad[:, a], k, 'valid') for a in range(4)], axis=1)          # camera move only
    eye_w = float(np.nanmedian(np.linalg.norm(points[:, 33] - points[:, 133], axis=1)))
    apart = float(np.nanmedian(np.linalg.norm(points[:, 33] - points[:, 263], axis=1)))

    base = np.empty((H, W, 3), np.uint8)
    base[:] = BG
    pen.text(base, 70, 48, 'EYE MEASUREMENT', 40, BONE, 'SemiBold Condensed')
    cv2.line(base, (72, 104), (150, 104), BRASS, 3, cv2.LINE_AA)
    big, close = (70, 130, 1100, 590), [(1200, 130, 650, 282), (1200, 438, 650, 282)]
    graph, bars = (70, 800, 1130, 200), (1270, 800, 580, 200)
    pen.text(base, graph[0], 750, 'EYES OPEN', 24)
    pen.text(base, bars[0], 750, 'BLINK TIMES IN MS', 24)
    for x, y, w, h in (graph, bars):
        cv2.rectangle(base, (x, y), (x + w, y + h), FACE, -1)
        cv2.line(base, (x, y + h), (x + w, y + h), STEEL, 2, cv2.LINE_AA)
    longest = max([300.0] + [1.05 * e['duration_ms'] for e in events if not e.get('double')])        # one scale for the whole film

    encoder = subprocess.Popen(
        [str(FFMPEG), '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS),
         '-i', '-', '-c:v', 'libx264', '-crf', '14', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
         str(folder / 'eyes-trailer.mp4')], stdin=subprocess.PIPE)
    wanted = np.searchsorted(times, np.arange(0, times[-1], 1 / FPS)).clip(0, len(times) - 1)
    frames, have, frame = iter(frames), -1, None
    for out_n, i in enumerate(wanted):
        while have < i:
            frame = next(frames)
            have += 1
            if have == i:
                frame = grade(frame)
        now, img, p = out_n / FPS, base.copy(), points[i]
        done = [e for e in events if e['at_s'] + e['duration_ms'] / 1000 <= now]
        blinking = any(e['at_s'] <= now <= e['at_s'] + e['half_closed_ms'] / 1000 for e in events)
        colour = BONE if blinking else BRASS

        x, y, w, h = big
        middle = (steady[i, :2] + steady[i, 2:]) / 2 + (0, 0.35 * apart)
        piece, to = view(frame, middle, min(apart * 4.6, frame.shape[1]), (w, h))
        if good[i]:
            for ring in (RING_R, RING_L):
                outline(piece, to(p[ring]), colour, 2)
                q = to(p[ring])
                lo, hi = q.min(0) - 16, q.max(0) + 16
                brackets(piece, int(lo[0]), int(lo[1]), int(hi[0]), int(hi[1]), 12, DIM)
        img[y:y + h, x:x + w] = piece
        brackets(img, x - 12, y - 12, x + w + 12, y + h + 12)

        for (x, y, w, h), ring, iris, a in zip(close, (RING_R, RING_L), (IRIS_R, IRIS_L), (0, 2)):
            piece, to = view(frame, steady[i, a:a + 2], eye_w * 2.4, (w, h))
            if good[i]:
                outline(piece, to(p[ring]), colour, 3)
                for q in to(p[ring]):
                    cv2.circle(piece, tuple(int(v) for v in q), 4, colour, -1, cv2.LINE_AA)
                if openness[i] > 0.5:
                    c = to(p[iris])
                    cv2.circle(piece, tuple(int(v) for v in c[0]), int(np.linalg.norm(c[1] - c[0])), DIM, 2, cv2.LINE_AA)
            img[y:y + h, x:x + w] = piece
            brackets(img, x - 8, y - 8, x + w + 8, y + h + 8, 18)

        x, y, w, h = graph
        left = now - SPAN_S

        def gx(t):
            return x + w * (t - left) / SPAN_S

        def gy(v):
            return y + h - 14 - (h - 52) * np.clip(v, -0.05, 1.15)

        label_end = -1e9
        for e in done:
            a, b = gx(e['at_s']), gx(e['at_s'] + e['half_closed_ms'] / 1000)
            if b > x and a > x:
                cv2.rectangle(img, (int(a) - 3, y + 34), (int(b) + 3, y + h - 2), DIM, -1)
                if a > x + 50 and (a + b) / 2 - 36 > label_end:
                    words = 'double' if e.get('double') else f"{e['duration_ms']:.0f} ms"
                    pen.text(img, (a + b) / 2, y + 4, words, 22, BONE, 'SemiBold Condensed', 'm', False)
                    label_end = (a + b) / 2 + 36
        seen = (times >= max(left, 0)) & (times <= now) & np.isfinite(openness)
        if seen.sum() > 1:
            outline(img, np.stack([gx(times[seen]), gy(openness[seen])], axis=1), BRASS, 3, False)
            cv2.circle(img, (int(gx(times[seen][-1])), int(gy(openness[seen][-1]))), 7, BONE, -1, cv2.LINE_AA)

        x, y, w, h = bars
        slots = 12
        timed = [e for e in done if not e.get('double')]
        for n, e in enumerate(timed[-slots:]):
            bx, step = x + 14, (w - 28) / slots
            x0, x1 = int(bx + n * step + 5), int(bx + (n + 1) * step - 5)
            top = int(y + h - (h - 44) * e['duration_ms'] / longest)
            newest = n == len(timed[-slots:]) - 1
            cv2.rectangle(img, (x0, top), (x1, y + h - 2), BRASS if newest else DIM, -1)
            pen.text(img, (x0 + x1) / 2, top - 27, f"{e['duration_ms']:.0f}", 20, BONE if newest else MUTED, 'SemiBold Condensed', 'm', False)

        pen.text(img, 1850, 48, f'BLINKS {len(done)}', 40, BONE, 'SemiBold Condensed', 'r')
        pen.text(img, 1850, 1028, f'{fps_measured:.0f} PICTURES PER SECOND', 20, MUTED, anchor='r')
        pen.text(img, 70, 1028, f'{int(now) // 60}:{int(now) % 60:02d}', 20, MUTED)
        encoder.stdin.write(img.tobytes())
        if out_n == len(wanted) // 2:
            cv2.imwrite(str(folder / 'preview.png'), img)
    encoder.stdin.close()
    if encoder.wait():
        raise RuntimeError('ffmpeg could not write the film.')
    return folder / 'eyes-trailer.mp4'


def make_film(folder):
    times = np.array(json.loads((folder / 'times.json').read_text()))
    print('Finding the eyes in every picture...', flush=True)
    points, brightness = track(folder)
    n = min(len(points), len(times))
    points, times = points[:n], times[:n]
    openness, events, result = measure(points, times)
    print('Drawing the film...', flush=True)
    path = render(folder, frames_of(folder), points, times, openness, events, brightness, result['frames_per_second'])
    ms = [e['duration_ms'] for e in events if not e.get('double')]
    print(f"  {times[-1]:.0f} s at {result['frames_per_second']:.0f} pictures per second, face found in "
          f"{100 * result['face_found_fraction']:.0f} %, brightness {brightness:.0f} of 255")
    print(f"  {len(events)} blinks, {len(ms)} of them timed" + (f", {min(ms):.0f} to {max(ms):.0f} ms, middle value {np.median(ms):.0f}" if ms else ''))
    print('FILM:', path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--camera', type=int, default=1)
    parser.add_argument('--exposure', type=float, default=-5,
                        help='Lowered to -6 by itself when the camera cannot keep up.')
    parser.add_argument('--gain', type=float, default=None, help='Camera gain: a brighter but grainier picture.')
    parser.add_argument('--seconds', type=float, default=40.0)
    parser.add_argument('--remake', type=Path, default=None)
    args = parser.parse_args()
    if args.remake:
        return make_film(args.remake)
    folder = OUT_DIR / datetime.now().strftime('%Y%m%d-%H%M%S')
    folder.mkdir(parents=True)
    print(f'RECORDING VIDEO OF YOUR FACE for {args.seconds:.0f} s, after {SETTLE_S:.0f} s to settle. Esc stops it.', flush=True)
    times = None
    try:
        times = record(folder, args.camera, args.exposure, args.gain, args.seconds)
    finally:
        if times is None:
            (folder / 'camera.avi').unlink(missing_ok=True)
            folder.rmdir()
            print('Stopped early: nothing kept.')
    if times is None:
        return
    print('CAMERA OFF.', flush=True)
    (folder / 'times.json').write_text(json.dumps(times.tolist()))
    make_film(folder)


if __name__ == '__main__':
    main()
