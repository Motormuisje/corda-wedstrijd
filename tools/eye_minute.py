"""One minute of eyelid measurements from the webcam.

Privacy: the camera is on for about a minute. Each picture is turned into two numbers (how open
each eye is) and then discarded. No picture or video is ever written to disk or sent anywhere.
What is saved: those numbers per frame, and the blink summary.

  eye_minute.py                         one minute on its own (asks for a self-rating first)
  eye_minute.py --kss 4                 same, with the self-rating given (1 alert ... 9 very sleepy)
  eye_minute.py --dry-run               no camera: made-up signal, alert
  eye_minute.py --dry-run tired         no camera: made-up signal, tired

guided_breathing.py --eyes starts this file by itself for the free-breathing minute.
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from eye_analysis import KSS, analyse_eyes, describe, eye_aspect_ratio, synthetic_minute

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / 'models' / 'face_landmarker.task'          # Google MediaPipe face landmarks, runs on this laptop
OUT_DIR = ROOT / 'experiments' / 'eyes'
RIGHT_EYE = [33, 160, 158, 133, 153, 144]                 # corner, upper, upper, corner, lower, lower
LEFT_EYE = [362, 385, 387, 263, 373, 380]
LEAD_S = 5.0                                              # camera opens this long before the minute starts


def make_landmarker():
    import mediapipe as mp
    from mediapipe.tasks.python import vision
    options = vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=MODEL.read_bytes()),
        running_mode=vision.RunningMode.IMAGE, num_faces=1)      # each frame on its own: no smoothing over time
    return vision.FaceLandmarker.create_from_options(options)


def eyes_in_frame(landmarker, frame_bgr):
    """Two numbers for one picture (left and right eye openness), or NaN when no face is found."""
    import cv2
    import mediapipe as mp
    rgb = np.ascontiguousarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
    found = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)).face_landmarks
    if not found:
        return float('nan'), float('nan')
    height, width = frame_bgr.shape[:2]
    points = np.array([(p.x * width, p.y * height) for p in found[0]])
    return eye_aspect_ratio(points[LEFT_EYE]), eye_aspect_ratio(points[RIGHT_EYE])


def open_camera(index=0, exposure=None):
    """Open the webcam and ask for the mode that can actually keep up.

    Blink timing needs 20 pictures per second or better. Many webcams reach 30 only in MJPG and
    fall to 10 or 15 in the default format whatever the light, so MJPG is requested first; a camera
    that does not offer it simply ignores the request. Run tools/camera_check.py when it is slow:
    it separates "wrong format" from "too dark".

    exposure: fixed exposure from that check (for example -6), which keeps the rate up in a dim
    room at the cost of a darker picture. None leaves the camera on automatic.
    """
    import cv2
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        cap.release()
        raise RuntimeError(f'Camera {index} could not be opened. Is another program using it?')
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))   # before the size: it changes the mode
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)
    if exposure is not None:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)                  # 0.25 = manual on most Windows drivers
        cap.set(cv2.CAP_PROP_EXPOSURE, exposure)
    return cap


def record(seconds, record_from=None, camera=0, exposure=None):
    """Returns clock times and eye numbers per frame. record_from is a time.time() value, or None for 'now'."""
    import cv2
    landmarker = make_landmarker()
    to_clock = time.time() - time.perf_counter()               # perf_counter is the finer clock on Windows
    if record_from is not None:
        time.sleep(max(0.0, record_from - LEAD_S - time.time()))
    cap = open_camera(camera, exposure)
    times, left, right, failures = [], [], [], 0
    try:
        if record_from is None:
            record_from = time.time() + 3.0                    # let the exposure settle
        while failures < 60:
            ok, frame = cap.read()
            now = time.perf_counter() + to_clock
            if not ok:
                failures += 1
                continue
            if now < record_from:
                continue
            if now >= record_from + seconds:
                break
            a, b = eyes_in_frame(landmarker, frame)
            times.append(now)
            left.append(a)
            right.append(b)
            del frame                                          # the picture is gone; only two numbers remain
    finally:
        if exposure is not None:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)              # back to automatic for other programs
        cap.release()
    if failures >= 60:
        raise RuntimeError('The camera stopped delivering pictures.')
    return np.array(times), np.array(left), np.array(right)


def both_eyes(left, right):
    """One openness number per frame: the mean of the two eyes."""
    return (np.asarray(left) + np.asarray(right)) / 2


def ask_kss():
    print('How do you feel right now?')
    for number, words in KSS.items():
        print(f'  {number}  {words}')
    while True:
        answer = input('Type a number from 1 to 9 and press Enter: ').strip()
        if answer in list('123456789'):
            return int(answer)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--seconds', type=float, default=60.0)
    parser.add_argument('--camera', type=int, default=0)
    parser.add_argument('--exposure', type=float, default=None,
                        help='Fixed exposure, e.g. -6, when camera_check.py recommends it. Default: automatic.')
    parser.add_argument('--kss', type=int, choices=range(1, 10), default=None,
                        help='Self-rating, 1 (extremely alert) to 9 (very sleepy). Asked if not given.')
    parser.add_argument('--person', default='', help='Short name, to keep one person\'s sessions together.')
    parser.add_argument('--label', default='')
    parser.add_argument('--dry-run', nargs='?', const='alert', choices=['alert', 'tired'], default=None)
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)       # used by guided_breathing.py
    parser.add_argument('--record-from', type=float, default=None, help=argparse.SUPPRESS)
    parser.add_argument('--out', default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.child:
        try:
            times, left, right = record(args.seconds, args.record_from, args.camera, args.exposure)
            np.savez_compressed(args.out, clock_s=times, ear_left=left, ear_right=right, error='')
        except Exception as problem:                           # the breathing session must still finish
            np.savez_compressed(args.out, clock_s=np.array([]), ear_left=np.array([]), ear_right=np.array([]),
                                error=str(problem))
        return

    if args.dry_run:
        print(f'DRY RUN: no camera. Made-up "{args.dry_run}" signal.', flush=True)
        t, ear = synthetic_minute(args.dry_run, args.seconds)
        print('\n'.join(describe(analyse_eyes(t, ear))))
        return

    kss = args.kss if args.kss is not None else ask_kss()      # asked before any result exists
    print(f'CAMERA SWITCHING ON for about {args.seconds + 5:.0f} seconds. Look at the screen as you normally would.',
          flush=True)
    times, left, right = record(args.seconds, None, args.camera, args.exposure)
    print('CAMERA OFF. No pictures were kept.', flush=True)
    t = times - times[0] if len(times) else times
    result = analyse_eyes(t, both_eyes(left, right))
    print('\n'.join(describe(result)))
    print(f'  self-rating: {kss} ({KSS[kss]})')
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = 'eyes-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    report = {'utc': datetime.now(timezone.utc).isoformat(), 'kind': 'eye_minute', 'person': args.person,
              'label': args.label, 'self_rating_kss': kss, 'eyes': result,
              'notes': ['No picture or video is saved: only two eye-openness numbers per frame.']}
    (OUT_DIR / (stem + '.json')).write_text(json.dumps(report, indent=2), encoding='utf-8')
    np.savez_compressed(OUT_DIR / (stem + '-features.npz'), time_s=t, ear_left=left, ear_right=right)
    print('REPORT:', OUT_DIR / (stem + '.json'))


if __name__ == '__main__':
    sys.exit(main())
