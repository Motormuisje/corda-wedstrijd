"""Record the live app's own page as video: nothing else on the screen gets in the picture.

It opens the running dashboard a second time in an invisible Edge or Chrome window and films that page.
It never starts the camera, the microphone or the sound; start dashboard/server.py and sensors.py first.

    .venv/Scripts/python.exe blender/record_app.py --seconds 90 --out blender/live/app-meten.mp4
        --panel       the small panel instead of the full dashboard
        --url URL     another address
        --keys 2:d    press a key in the filmed page, here "d" after 2 seconds (repeatable)

Needs: opencv (already there) and websocket-client.
"""
import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import websocket

PLACES = [r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
          r'C:\Program Files\Google\Chrome\Application\chrome.exe', r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe']


class Page:
    def __init__(self, url, width, height, scale):
        browser = next((p for p in PLACES if os.path.exists(p)), None) or shutil.which('msedge') or shutil.which('chrome')
        if not browser:
            raise SystemExit('Edge or Chrome not found.')
        self.profile = tempfile.mkdtemp(prefix='app-film-')
        self.process = subprocess.Popen(
            [browser, '--headless=new', '--remote-debugging-port=0', '--remote-allow-origins=*', f'--user-data-dir={self.profile}',
             '--no-first-run', '--no-default-browser-check', '--hide-scrollbars', f'--window-size={width},{height}', 'about:blank'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = Path(self.profile) / 'DevToolsActivePort'
        for _ in range(100):
            if port_file.exists() and port_file.read_text().strip():
                break
            time.sleep(0.1)
        port = port_file.read_text().split()[0]
        pages = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json'))
        self.ws = websocket.create_connection(next(p for p in pages if p['type'] == 'page')['webSocketDebuggerUrl'], max_size=None)
        self.n = 0
        self.call('Page.enable')
        self.call('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=scale, mobile=False)
        self.call('Page.navigate', url=url)
        time.sleep(2)

    def call(self, method, **params):
        self.n += 1
        mine = self.n
        self.ws.send(json.dumps({'id': mine, 'method': method, 'params': params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get('id') == mine:
                if 'error' in m:
                    raise RuntimeError(f'{method}: {m["error"]}')
                return m.get('result')

    def picture(self):
        data = self.call('Page.captureScreenshot', format='jpeg', quality=95, optimizeForSpeed=True)['data']
        return cv2.imdecode(np.frombuffer(base64.b64decode(data), np.uint8), 1)

    def close(self):
        try:
            self.call('Browser.close')
        except Exception:
            pass
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            self.process.terminate()
        shutil.rmtree(self.profile, ignore_errors=True)


def film(url, seconds, out, width=1920, height=1080, scale=1.0, fps=30, keys=()):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    page = Page(url, width, height, scale)
    size = (int(width * scale), int(height * scale))
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*'mp4v'), fps, size)
    try:
        start, todo, done, shown = time.perf_counter(), sorted(keys), 0, 0
        while done < seconds * fps:
            while todo and time.perf_counter() - start >= todo[0][0]:
                k = todo.pop(0)[1]
                page.call('Input.dispatchKeyEvent', type='keyDown', key=k, text=k if len(k) == 1 else '')
                page.call('Input.dispatchKeyEvent', type='keyUp', key=k)
            frame = page.picture()
            if (frame.shape[1], frame.shape[0]) != size:
                frame = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
            shown += 1
            due = min(int(seconds * fps), int((time.perf_counter() - start) * fps) + 1)
            while done < due:                                    # repeat a picture if needed, so the film keeps real time
                writer.write(frame)
                done += 1
            time.sleep(max(0.0, start + done / fps - time.perf_counter()))
    finally:
        writer.release()
        page.close()
    print(f'{out}: {done / fps:.0f} s, {shown / seconds:.0f} new pictures per second')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--seconds', type=float, default=60)
    p.add_argument('--out', required=True)
    p.add_argument('--panel', action='store_true')
    p.add_argument('--url')
    p.add_argument('--keys', action='append', default=[])
    a = p.parse_args()
    url = a.url or ('http://localhost:8000/panel' if a.panel else 'http://localhost:8000/')
    try:
        urllib.request.urlopen(url, timeout=3).read(1)
    except OSError:
        sys.exit(f'Nothing answers on {url}. Start dashboard/server.py first.')
    keys = [(float(k.split(':')[0]), k.split(':', 1)[1]) for k in a.keys]
    if a.panel:
        film(url, a.seconds, a.out, 380, 560, 1.9, keys=keys)
    else:
        film(url, a.seconds, a.out, 1280, 720, 1.5, keys=keys)


if __name__ == '__main__':
    main()
