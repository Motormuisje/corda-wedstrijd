"""Film the use case: open OME in the browser, do the routine, plan tasks, work, check again, get the warning.

    .venv/Scripts/python.exe blender/film_usecase.py            writes blender/live/usecase.mp4 (12 s)

The screens are the real app (dashboard/server.py with index.html and panel.html), from a private copy on its own
port, filmed picture by picture. Nothing is measured: no camera, no sound. The readings are made up for this story, so
the app itself shows its DEMODATA label. The browser frame, the two work pages and the warning card are drawn here.
Nothing is saved to experiments/.
"""
import math
import subprocess
import sys
import threading
import time
from datetime import timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.argv = ['server.py']                                         # the app reads its options from here: none
for folder in ('tools', 'dashboard', 'blender'):
    sys.path.insert(0, str(ROOT / folder))
import planner                                                   # noqa: E402
import record_app                                                # noqa: E402
import server                                                    # noqa: E402
import trailer_eyes as te                                        # noqa: E402

WARNING = ('U WERKT ONDER VERMOEIDHEID', 'Neem een pauze!')
PORT, FPS = 8126, 30
T_LOAD, T_ROUTINE, T_TASKS, T_WORK, T_CHECK, T_WARN, T_END = 1.1, 1.9, 4.2, 6.7, 9.0, 9.8, 12.0
BAR = 96                                                         # height of the browser's own top
ALERT, CHROME, TAB = (58, 112, 229), (30, 34, 36), (44, 50, 53)  # colours are blue, green, red
TASKS = [('Voorstel schrijven', '13:00', '14:00', 'deep'), ('Cijfers analyseren', '14:00', '15:00', 'deep'),
         ('Rapport nalezen', '15:00', '16:00', 'deep'), ('Mails beantwoorden', '16:00', '16:30', 'light')]

WORK_PAGE = """<!DOCTYPE html><meta charset=utf-8><style>
body{margin:0;background:#1b1916;font-family:Bahnschrift,sans-serif;color:#2a261f}
.paper{position:absolute;left:70px;top:34px;width:700px;height:640px;background:#cfc7b4;padding:38px 50px;box-sizing:border-box}
h1{font-size:30px;margin:0 0 18px} p{font-size:17px;line-height:1.62;margin:0;white-space:pre-wrap}
.bars{position:absolute;left:50px;bottom:70px;display:flex;gap:18px;align-items:flex-end;height:380px}
.bars i{display:block;width:62px;background:#8b7a55}
#two{display:none}</style>
<div class=paper id=one><h1>Voorstel</h1><p id=t></p></div>
<div class=paper id=two><h1>Cijfers van dit kwartaal</h1><div class=bars id=b></div></div>
<script>
const text="Met dit voorstel willen we de werkdag beter laten aansluiten op hoe mensen zich voelen. Wie moe is, maakt meer fouten en doet langer over hetzelfde werk.\\n\\nWe stellen drie stappen voor. Eerst meten we kort, aan het begin van de dag. Daarna plannen we zwaar werk op het moment dat iemand het aankan. Tot slot meten we opnieuw, zodat een pauze op tijd komt en niet pas als het te laat is.\\n\\nDe kosten blijven beperkt, omdat er geen extra toestellen nodig zijn.";
const h=[.42,.55,.5,.68,.74,.6,.83,.92];
b.innerHTML=h.map(()=>'<i></i>').join('');
function work(page,share){one.style.display=page==1?'block':'none';two.style.display=page==2?'block':'none';
 t.textContent=text.slice(0,Math.round(text.length*share));
 [...b.children].forEach((x,i)=>x.style.height=380*h[i]*Math.max(0,Math.min(1,share*h.length-i))+'px');return 1}
</script>"""


def rounded(img, x0, y0, x1, y1, r, colour):
    cv2.rectangle(img, (x0 + r, y0), (x1 - r, y1), colour, -1)
    cv2.rectangle(img, (x0, y0 + r), (x1, y1 - r), colour, -1)
    for cx in (x0 + r, x1 - r):
        for cy in (y0 + r, y1 - r):
            cv2.circle(img, (cx, cy), r, colour, -1, cv2.LINE_AA)


def browser(img, pen, tabs, active, address, caret=False, ticked=()):
    """The top of a browser window: tabs, and the address bar."""
    img[:BAR] = CHROME
    for i, title in enumerate(tabs):
        x = 18 + i * 330
        if i == active:
            rounded(img, x, 8, x + 318, 60, 10, TAB)
        pen.text(img, x + 22, 13, title, 25, te.BONE if i == active else te.MUTED, 'SemiBold Condensed', gap=False)
        if i in ticked:
            cv2.polylines(img, [np.array([(x + 268, 31), (x + 277, 40), (x + 294, 18)])], False, te.BRASS, 4, cv2.LINE_AA)
    img[46:BAR] = TAB
    rounded(img, 130, 52, 1790, 90, 18, CHROME)
    for x in (40, 80):
        s = 1 if x == 80 else -1
        cv2.polylines(img, [np.array([(x - 5 * s, 63), (x + 4 * s, 71), (x - 5 * s, 79)])], False, te.MUTED, 3, cv2.LINE_AA)
    pen.text(img, 160, 56, address + ('|' if caret else ''), 25, te.BONE, 'SemiLight Condensed', gap=False)


def cursor(img, x, y, press=False):
    if press:
        cv2.circle(img, (int(x), int(y)), 30, te.BRASS, 3, cv2.LINE_AA)
    arrow = np.array([(0, 0), (0, 34), (8, 27), (14, 40), (20, 37), (14, 25), (25, 25)]) + (int(x), int(y))
    cv2.fillPoly(img, [arrow], (245, 245, 245), cv2.LINE_AA)
    cv2.polylines(img, [arrow], True, (20, 20, 20), 2, cv2.LINE_AA)


def ease(t, a, b):
    s = min(1.0, max(0.0, (t - a) / (b - a)))
    return s * s * (3 - 2 * s)


def main():
    state = server.STATE
    http = ThreadingHTTPServer(('127.0.0.1', PORT), server.Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    full = record_app.Page(f'http://localhost:{PORT}/', 1280, 656, 1.5)
    panel = record_app.Page(f'http://localhost:{PORT}/panel', 380, 560, 1.5)
    html = Path(full.profile) / 'work.html'
    html.write_text(WORK_PAGE, encoding='utf-8')
    work = record_app.Page(html.as_uri(), 1280, 656, 1.5)
    js = lambda page, code: page.call('Runtime.evaluate', expression=code, awaitPromise=True, returnByValue=True).get('result', {}).get('value')
    js(full, "document.getElementById('name').textContent='OME'; 1")        # APP_NAME in index.html still says "Naam volgt"

    day = state.now()
    at = lambda clock: planner._at(day, clock)
    state.kss, state.agenda = 4, []
    feeling = {'fatigue': 24.0, 'blink_ms': 215.0, 'perclos': 1.0, 'blinks_min': 17.0, 'breath_rpm': 14.0}

    def feed(t):
        """Keep the made-up readings fresh, marked as such, with a breathing line that moves at film speed."""
        rate = feeling['breath_rpm'] / 60
        wave = [0.7 * math.sin(2 * math.pi * rate * (t - 30 + k * 0.1)) for k in range(301)]
        state.measure({**feeling, 'breath_wave': wave, 'simulated': True})

    pen, out = te.Pen(), ROOT / 'blender' / 'live' / 'usecase.mp4'
    encoder = subprocess.Popen([str(te.FFMPEG), '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', '1920x1080',
                                '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                                str(out)], stdin=subprocess.PIPE)
    done = set()

    def once(name):
        if name in done:
            return False
        done.add(name)
        return True

    try:
        for n in range(int(T_END * FPS)):
            t, img = n / FPS, np.full((1080, 1920, 3), te.BG, np.uint8)
            if t < T_ROUTINE:                                    # 1. open the app
                address = 'localhost:8000'
                typed = address[:int(len(address) * min(1, max(0, (t - 0.15) / 0.6)))]
                if t >= T_LOAD:
                    img[BAR:] = full.picture()
                browser(img, pen, ['OME' if t >= T_LOAD else 'Nieuw tabblad'], 0, typed, t < T_LOAD and int(t * 4) % 2 == 0)
            elif t < T_TASKS:                                    # 2. the routine: the app's own breathing exercise
                feed(t)
                if once('routine'):
                    time.sleep(0.5)
                    js(full, "window.__b=performance.now(); window.__f=0; performance.now=()=>window.__b+window.__f; openPacer(); 1")
                    time.sleep(0.5)
                    if js(full, "document.getElementById('pacer').hidden"):
                        raise RuntimeError('The breathing exercise did not open.')
                js(full, f"window.__f={1000 * (4.2 + 1.4 * (t - T_ROUTINE))}; "
                         "new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))).then(()=>1)")
                img[BAR:] = full.picture()
                browser(img, pen, ['OME'], 0, 'localhost:8000')
            elif t < T_WORK:                                     # 3. plan the tasks
                if once('tasks'):
                    js(full, 'closePacer(); 1')
                    state.window = None
                    state._add_point(day, {'fatigue': 24.0, 'breath_rpm': 14.0}, True)
                feed(t)
                for i, (title, a, b, kind) in enumerate(TASKS):
                    if t >= T_TASKS + 0.35 + 0.42 * i and once(title):
                        state.agenda = state.agenda + [{'title': title, 'start': at(a), 'end': at(b), 'kind': kind, 'fixed': False}]
                        time.sleep(0.4)
                if len(done) < 4:
                    time.sleep(0.2)
                img[BAR:] = full.picture()
                browser(img, pen, ['OME'], 0, 'localhost:8000')
            else:                                                # 4. work, with the panel beside it
                if once('work'):
                    js(panel, "document.getElementById('rating').hidden=true; 1")
                half = T_WORK + (T_CHECK - T_WORK) / 2
                page = 1 if t < half else 2
                share = min(1.0, (t - T_WORK) / (half - T_WORK - 0.15) if page == 1 else (t - half) / (T_CHECK - half - 0.15))
                state.elapsed = 120.0 * ease(t, T_WORK, T_CHECK)                 # the demo clock: one second is one minute
                for clock, tired in (('13:30', 33.0), ('14:00', 41.0), ('14:30', 52.0)):     # the app's own half-hourly checks
                    if state.now() >= at(clock) and once(clock):
                        feeling.update(fatigue=tired, blink_ms=202 + 0.57 * tired, breath_rpm=14 - 2 * (tired - 24) / 54)
                        state._add_point(at(clock), {'fatigue': tired, 'breath_rpm': feeling['breath_rpm']})
                        time.sleep(0.6)
                if t >= T_CHECK + 0.25 and once('check'):
                    state.begin_check()
                    time.sleep(0.6)
                if t >= T_WARN and once('warn'):
                    feeling.update(fatigue=78.0, blink_ms=246.0, perclos=4.0, blinks_min=20.0, breath_rpm=11.0)
                    feed(t)
                    state.window = None
                    state._add_point(state.now(), {'fatigue': 78.0, 'breath_rpm': 11.0})
                    time.sleep(0.8)
                feed(t)
                js(work, f'work({page},{share})')
                img[BAR:] = work.picture()
                px, py = 1310, 190
                cv2.rectangle(img, (px - 3, py - 3), (px + 573, py + 843), te.STEEL, -1)
                img[py:py + 840, px:px + 570] = panel.picture()
                ticked = [i for i, at_s in ((1, half - 0.2), (2, T_CHECK - 0.15)) if t >= at_s]
                browser(img, pen, ['OME', 'Voorstel schrijven', 'Cijfers analyseren'], page, 'voorstel.docx' if page == 1 else 'cijfers.xlsx',
                        ticked=ticked)
                if T_CHECK - 0.4 < t < T_WARN + 0.2:
                    s = ease(t, T_CHECK - 0.4, T_CHECK + 0.2)
                    cursor(img, 900 + s * 680, 620 + s * 306, abs(t - T_CHECK - 0.25) < 0.1)
                if t >= T_WARN + 0.25:                           # 5. the warning
                    s = ease(t, T_WARN + 0.25, T_WARN + 0.55)
                    x0, y0, x1, y1 = 120, 400 + int(40 * (1 - s)), 1240, 730 + int(40 * (1 - s))
                    over = img.copy()
                    over[BAR:] = (over[BAR:] * 0.45).astype(np.uint8)
                    over[py - 3:py + 843, px - 3:px + 573] = img[py - 3:py + 843, px - 3:px + 573]
                    rounded(over, x0, y0, x1, y1, 22, ALERT)
                    rounded(over, x0 + 7, y0 + 7, x1 - 7, y1 - 7, 17, te.BG)
                    beat = 0.55 + 0.45 * math.cos(2 * math.pi * (t - T_WARN - 0.55) / 0.8)
                    block = tuple(int(b + (a - b) * beat) for a, b in zip(ALERT, te.BG))
                    cv2.rectangle(over, (x0 + 50, y0 + 70), (x0 + 120, y1 - 70), te.BONE, 6, cv2.LINE_AA)       # a battery, nearly empty
                    cv2.rectangle(over, (x0 + 72, y0 + 56), (x0 + 98, y0 + 66), te.BONE, -1)
                    cv2.rectangle(over, (x0 + 60, y1 - 120), (x0 + 110, y1 - 80), block, -1)
                    pen.text(over, x0 + 170, y0 + 62, WARNING[0], 60, ALERT, 'SemiBold Condensed')
                    pen.text(over, x0 + 170, y0 + 160, WARNING[1], 88, te.BONE, 'SemiBold Condensed', gap=False)
                    img = cv2.addWeighted(over, s, img, 1 - s, 0)
            encoder.stdin.write(img.tobytes())
    finally:
        encoder.stdin.close()
        for page in (full, panel, work):
            page.close()
    if encoder.wait():
        raise SystemExit('ffmpeg could not write the film.')
    print('FILM:', out)


if __name__ == '__main__':
    main()
