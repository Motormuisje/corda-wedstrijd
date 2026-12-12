"""Why is the camera slow? Measures the frame rate under a few settings and says which one wins.

Blink timing needs at least 20 pictures per second: at 15 per second one picture is 67 ms, and the
whole published difference between an alert and a drowsy blink is about 57 ms.

Two things usually hold a webcam back, and this tells them apart:

  - **The format.** Many webcams reach 30 per second only in MJPG. Left on the default YUY2 they
    deliver 10 to 15 at 640x480, in any light.
  - **The light.** In a dim room the camera lengthens its exposure and the frame rate falls with it.
    A fixed, shorter exposure forces the rate back up, at the cost of a darker picture, which can
    stop the face being found. The face-found column is there to catch that.

Nothing else may be using the camera while this runs.

  camera_check.py                  try the usual settings
  camera_check.py --camera 1       another camera
  camera_check.py --seconds 4      longer per setting
"""
import argparse
import time
import numpy as np

SETTINGS = [
    ('as it is now', {}),
    ('MJPG', {'fourcc': 'MJPG'}),
    ('MJPG + fixed exposure', {'fourcc': 'MJPG', 'exposure': -6}),
    ('MJPG + shorter exposure', {'fourcc': 'MJPG', 'exposure': -7}),
]


def measure(index, seconds, fourcc=None, exposure=None, landmarker=None):
    import cv2
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        return None
    try:
        if fourcc:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)
        if exposure is not None:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)      # 0.25 means manual on most Windows drivers
            cap.set(cv2.CAP_PROP_EXPOSURE, exposure)
        for _ in range(8):                                  # let the camera settle into the new mode
            cap.read()
        times, faces, brightness = [], 0, []
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            ok, frame = cap.read()
            if not ok:
                continue
            times.append(time.perf_counter())
            if landmarker is not None:
                import eye_minute as em
                left, right = em.eyes_in_frame(landmarker, frame)
                faces += int(np.isfinite(left))
                brightness.append(float(frame.mean()))
        if len(times) < 3:
            return None
        gaps = np.diff(times)
        return {'frames': len(times), 'fps': 1 / float(np.median(gaps)),
                'slowest_gap_ms': float(gaps.max() * 1000),
                'face_fraction': faces / len(times) if landmarker is not None else None,
                'brightness': float(np.mean(brightness)) if brightness else None}
    finally:
        cap.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--camera', type=int, default=0)
    parser.add_argument('--seconds', type=float, default=3.0)
    parser.add_argument('--no-face', action='store_true', help='Only the frame rate, do not look for a face.')
    args = parser.parse_args()

    landmarker = None
    if not args.no_face:
        import eye_minute as em
        landmarker = em.make_landmarker()
    print('Sit where you normally sit. Nothing else may be using the camera.\n')
    print(f"{'setting':26} {'per second':>11} {'slowest gap':>12} {'face found':>11} {'brightness':>11}")
    results = []
    for name, options in SETTINGS:
        got = measure(args.camera, args.seconds, landmarker=landmarker, **options)
        if got is None:
            print(f'{name:26} {"camera would not open or gave no pictures":>45}')
            continue
        results.append((name, options, got))
        face = '-' if got['face_fraction'] is None else f"{100 * got['face_fraction']:.0f} %"
        bright = '-' if got['brightness'] is None else f"{got['brightness']:.0f}/255"
        print(f"{name:26} {got['fps']:>8.1f}    {got['slowest_gap_ms']:>9.0f} ms {face:>11} {bright:>11}")

    print()
    usable = [(n, o, g) for n, o, g in results
              if g['fps'] >= 20 and (g['face_fraction'] is None or g['face_fraction'] >= 0.8)]
    if not usable:
        best = max(results, key=lambda r: r[2]['fps']) if results else None
        print('Nothing reached 20 per second with the face still found.')
        if best:
            print(f"Best was {best[0]} at {best[2]['fps']:.1f} per second.")
        print('More light on your face is the thing that helps most; a lamp beside the screen beats a')
        print('ceiling light. Failing that, the eye half cannot be measured in this room right now.')
        return
    pick = min(usable, key=lambda r: len(r[1]))          # the simplest setting that works
    print(f"Use: {pick[0]}  ({pick[2]['fps']:.1f} per second, face found "
          f"{100 * pick[2]['face_fraction']:.0f} % of the time)" if pick[2]['face_fraction'] is not None
          else f"Use: {pick[0]}  ({pick[2]['fps']:.1f} per second)")
    if pick[1]:
        print('Settings:', ', '.join(f'{k}={v}' for k, v in pick[1].items()))


if __name__ == '__main__':
    main()
