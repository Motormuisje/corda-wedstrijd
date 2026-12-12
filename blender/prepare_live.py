"""Make a phone clip fit the film: 30 pictures a second, 1080 high, no sound, only the seconds you want.

    .venv/Scripts/python.exe blender/prepare_live.py "C:/path/IMG_1234.MOV" 1-moe --from 3 --seconds 6

Names the film looks for, in blender/live/:  1-moe   2-adem   3-ogen   app-adem   app-ogen
The original is only read, never changed. Nothing leaves this laptop.
"""
import argparse
from pathlib import Path
import cv2

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument('source')
p.add_argument('name', choices=['1-moe', '2-adem', '3-ogen', 'app-adem', 'app-ogen'])
p.add_argument('--from', dest='start', type=float, default=0.0)
p.add_argument('--seconds', type=float, default=8.0)
a = p.parse_args()
clip = cv2.VideoCapture(a.source)
if not clip.isOpened():
    raise SystemExit(f'Cannot open {a.source}')
out = Path(__file__).with_name('live') / f'{a.name}.mp4'
out.parent.mkdir(exist_ok=True)
writer, written, shown = None, 0, None
while written < a.seconds * 30:
    ok, frame = clip.read()
    if not ok:
        break
    at = clip.get(cv2.CAP_PROP_POS_MSEC) / 1000 - a.start
    if at < 0:
        continue
    if writer is None:
        h = 1080
        w = round(frame.shape[1] * h / frame.shape[0] / 2) * 2
        writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*'mp4v'), 30, (w, h))
    while written <= at * 30 and written < a.seconds * 30:
        writer.write(cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA))
        written += 1
if writer is None:
    raise SystemExit('No pictures found after that start time.')
writer.release()
print(f'{out}: {written / 30:.1f} s, {w} x {h}')
