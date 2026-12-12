"""Live breathing meter: a rolling measurement, shown on an instrument dial.

Plays the same three quiet high pitches as the guided session and listens
continuously. Every second it analyses the last 40 seconds with the rule tested
in the guided sessions (four of five signals must agree, tone strong enough).
It shows a rate only then; otherwise it says so. Natural breathing was the
weakest case in testing, so "no reading" is common and correct.

It also GUESSES whether you are breathing in or out, from the way the echo turns
(chest toward the laptop = shorter path). This is experimental: on the saved guided
sessions it was right 67 % of the time in one room and 51 % in another, where 50 %
is a coin flip. It stays silent unless a rate is confirmed and the turning is clear.

Stores only low-rate carrier measurements and the readings, never raw audio.

  live_meter.py                         run until Esc (or 10 minutes)
  live_meter.py --label "who, where"    note saved with the session
  live_meter.py --dry-run               no sound, no microphone: made-up breathing at 13 per minute
  live_meter.py --dry-run --no-window --seconds 60     silent self-test, prints the readings
"""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
import argparse
import json
import math
import queue
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from scipy import signal
import pacer_window as look
import speaker_volume
from acoustic_breath_trial import (FS, LEVEL, MIC_NAME, SPEAKER_NAME, feature_traces, lag_consensus_v2,
                                   spectral_summary)
from guided_breathing import CARRIERS, DEFAULT_VOLUME, TONE_OK_DB

OUT_DIR = Path(__file__).resolve().parent.parent / 'experiments' / 'live'
BLOCK = 480                     # 10 ms of audio; a whole number of cycles of every pitch (--block-ms)
FRAME_MS = 8                    # asks for the next Windows timer tick: about 60 redraws per second
WINDOW_S, FIRST_S = 40, 30      # analysis window; earliest moment a rate is shown
SUSPECT_ABOVE = 25.0            # random noise tends to look like 25-30 breaths per minute
CHART_LAP_S = 40                # one lap of the circular chart
TRACE_FULL_SCALE = 0.25         # log-amplitude swing that fills the chart; fixed, never auto-scaled
TURN_FIT_S, TURN_LOOK_S = 8, 1.0    # in/out guess: seconds used to find the still part of the echo, and to watch it turn
FROZEN_S = 3.0                  # if the window stops refreshing this long, the tone is silenced
TURN_CLEAR = 0.3                # radians; weaker turning than this is shown as "not sure"


def echo_turning(z):
    """How far the moving part of the echo turned in the last second, averaged over all signals.

    z: complex measurements at 20 per second, one column per tone and microphone, newest last, at
    least TURN_FIT_S long. Each column is a fixed point (direct sound, furniture) plus a part that
    turns as the chest moves. A circle fitted to the last seconds gives the fixed point. Positive
    means the path is getting shorter: the chest comes closer, read as breathing in.
    """
    z = z[-TURN_FIT_S * 20:]
    k = int(TURN_LOOK_S * 20)
    total = 0.0
    for column in z.T:
        mean = column.mean()
        x, y = (column - mean).real, (column - mean).imag
        (a, b, c), *_ = np.linalg.lstsq(np.stack([x, y, np.ones(len(x))], axis=1), x * x + y * y, rcond=None)
        centre = complex(a / 2, b / 2)
        radius = math.sqrt(max(c + abs(centre) ** 2, 1e-30))
        moving = column[-k - 1:] - mean - centre
        turned = np.angle(moving[1:] * moving[:-1].conj()).sum()
        total += turned * min(1.0, column.std() / radius)      # a nearly straight path says little
    return total / z.shape[1]


class Engine:
    """Speakers and microphone. The audio callback only copies data; analysis happens elsewhere."""

    def __init__(self):
        n = np.arange(480)
        tone = sum(LEVEL * np.sin(2 * np.pi * carrier * n / FS) for carrier in CARRIERS).astype(np.float32)
        self.out_block = np.repeat(np.tile(tone, BLOCK // 480)[:, None], 2, axis=1)
        self.fade_in = np.linspace(0, 1, 4800, dtype=np.float32)[:, None]        # 100 ms, no click
        self.blocks_out, self.status_events, self.latency_ms = 0, 0, None
        self.queue, self.stream = queue.Queue(), None
        # Set and refreshed by LiveWindow only. None = no window to watch, so other programs that use
        # this class (work_check.py, the dashboard's sensors.py) keep their tone.
        self.alive = None

    def callback(self, indata, outdata, _frames, _time, status):
        if status:
            self.status_events += 1
        start = self.blocks_out * BLOCK
        if start < len(self.fade_in):
            outdata[:] = self.out_block * self.fade_in[start:start + BLOCK]
        else:
            outdata[:] = self.out_block
        if self.alive is not None and time.perf_counter() - self.alive > FROZEN_S:
            outdata[:] = 0                           # never keep playing behind a frozen window
        self.blocks_out += 1
        self.queue.put(indata.copy())

    def start(self):
        import sounddevice as sd
        devices, hosts = sd.query_devices(), sd.query_hostapis()

        def device(name, direction):
            matches = [i for i, d in enumerate(devices) if d['name'] == name
                       and hosts[d['hostapi']]['name'] == 'Windows WASAPI'
                       and d['max_' + direction + '_channels'] >= 2]
            if len(matches) != 1:
                raise RuntimeError('Built-in audio device is not uniquely available: ' + name)
            return matches[0]

        # Microphone side as fresh as possible; speaker side buffered generously (a steady tone can wait).
        self.stream = sd.Stream(samplerate=FS, blocksize=BLOCK, channels=2, dtype='float32', latency=('low', 'high'),
                                device=(device(MIC_NAME, 'input'), device(SPEAKER_NAME, 'output')),
                                callback=self.callback)
        self.stream.start()
        self.latency_ms = [round(1000 * value, 1) for value in self.stream.latency]

    def stop(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None


class Synthetic:
    """Dry-run stand-in for the microphone: each tone is a fixed echo plus one from a moving chest."""

    def __init__(self, breaths_per_minute=13.0):
        self.rate, self.sample, self.status_events, self.latency_ms = breaths_per_minute, 0, 0, None
        self.queue, self.rng = queue.Queue(), np.random.default_rng(3)
        self.running = False

    def block(self):
        t = (self.sample + np.arange(BLOCK)) / FS
        self.sample += BLOCK
        chest = 1.2 * np.sin(2 * np.pi * self.rate / 60 * t)       # rising = breathing in = turning forward
        left, right = np.zeros(BLOCK), np.zeros(BLOCK)
        for carrier, strength in zip(CARRIERS, (3e-4, 4e-4, 2.5e-4)):
            wt = 2 * np.pi * carrier * t
            left += strength * (np.sin(wt + 0.4) + 0.12 * np.sin(wt + 1.5 + chest))
            right += 0.8 * strength * (np.sin(wt + 1.1) + 0.10 * np.sin(wt + 2.4 + chest))
        return (np.stack([left, right], axis=1) + 4e-6 * self.rng.standard_normal((BLOCK, 2))).astype(np.float32)

    def start(self):
        self.running = True

        def loop():
            next_time = time.perf_counter()
            while self.running:
                self.queue.put(self.block())
                next_time += BLOCK / FS
                time.sleep(max(0.0, next_time - time.perf_counter()))

        threading.Thread(target=loop, daemon=True).start()

    def breathing_in(self, t):
        return math.cos(2 * math.pi * self.rate / 60 * t) > 0

    def stop(self):
        self.running = False


class Meter:
    """Turns audio blocks into the rolling measurement."""

    def __init__(self, capacity_s=900):
        self.refs = {c: np.exp(-2j * np.pi * c * np.arange(480) / FS).astype(np.complex64) for c in CARRIERS}
        # 100 measurements per second for the whole session, written in place (no copying while running).
        self.buf = {c: np.zeros((capacity_s * 100, 2), dtype=np.complex64) for c in CARRIERS}
        self.n, self.capacity = 0, capacity_s * 100
        self.lowpass = signal.butter(4, 4, fs=100, output='sos')
        self.band100 = signal.butter(2, [0.1, 0.6], btype='band', fs=100, output='sos')
        self.latest, self.log, self.busy = None, [], False
        self.display_carrier = None      # pitch drawn on the dial; changes only for a clearly stronger one
        self.turning, self.guess, self.direction_log = 0.0, None, []

    def feed(self, block):
        chunks = block.reshape(-1, 480, 2)
        count = len(chunks)
        if self.n + count > self.capacity:
            return
        for carrier in CARRIERS:
            self.buf[carrier][self.n:self.n + count] = 2 * np.einsum('bsc,s->bc', chunks, self.refs[carrier]) / 480
        self.n += count

    @property
    def elapsed(self):
        return self.n / 100

    def smooth(self, carrier, seconds=None, n=None):
        """Same anti-alias filter and 20-per-second rate as the recorded sessions."""
        n = self.n if n is None else n
        data = self.buf[carrier][:n] if seconds is None else self.buf[carrier][max(0, n - int(round(seconds * 100))):n]
        return signal.sosfiltfilt(self.lowpass, data, axis=0)[::5]

    def trace(self):
        """The line on the dial: loudness of the tone, breathing-speed changes only, up to this instant.

        Recomputed for every frame with a filter that adds no delay, so the newest point is the newest
        measurement. The last half second or so is provisional and is refined as more sound arrives.
        """
        n = self.n
        if n < 300:
            return None
        carrier = self.display_carrier or max(
            CARRIERS, key=lambda c: float(np.median(abs(self.buf[c][n - 300:n, 0]))))
        first = max(0, n - CHART_LAP_S * 100)
        amplitude = np.log(np.maximum(abs(self.buf[carrier][first:n, 0]), 1e-12))
        values = signal.sosfiltfilt(self.band100, signal.detrend(amplitude))
        times = (first + np.arange(len(values)) + 0.5) / 100
        return times[::-1][::5][::-1], values[::-1][::5][::-1]     # 20 points per second, newest kept

    def update_direction(self):
        """Experimental guess: 'in', 'out' or None (not sure). Call up to 20 times per second."""
        n = self.n - self.n % 5
        need = TURN_FIT_S * 100
        if n < need or (self.direction_log and n / 100 - self.direction_log[-1][0] < 0.05):
            return
        z = np.concatenate([self.buf[c][n - need:n].reshape(-1, 5, 2).mean(axis=1) for c in CARRIERS], axis=1)
        self.turning = echo_turning(z)
        sure = bool(self.latest and self.latest['reading'] and abs(self.turning) >= TURN_CLEAR)
        self.guess = ('in' if self.turning > 0 else 'out') if sure else None
        self.direction_log.append((n / 100, round(self.turning, 3), self.guess))

    def analyse(self):
        n = self.n
        elapsed = n / 100
        if elapsed < 6:
            return None
        seconds = min(WINDOW_S, math.floor(elapsed))
        smooth = {c: self.smooth(c, seconds, n) for c in CARRIERS}
        levels = {c: (20 * np.log10(np.maximum(np.median(abs(smooth[c]), axis=0), 1e-12))).tolist() for c in CARRIERS}
        chosen = max(CARRIERS, key=lambda c: max(levels[c]))                      # strongest arrival, as in guided
        tone_ok = bool(max(levels[chosen]) >= TONE_OK_DB)
        # The rate always uses the strongest pitch. The drawn line keeps its pitch unless another is 3 dB
        # stronger, because two near-equal pitches swapping every few seconds makes the line jump.
        if self.display_carrier is None or max(levels[chosen]) > max(levels[self.display_carrier]) + 3:
            self.display_carrier = chosen
        z = smooth[chosen]
        result = {'t': round(elapsed, 1), 'window_s': seconds, 'carrier_hz': chosen, 'tone_db': levels[chosen],
                  'tone_ok': tone_ok, 'rate': None, 'agreeing': None, 'consistent': False, 'reading': False}
        if elapsed >= FIRST_S:
            summaries = {name: spectral_summary(trace) for name, trace in feature_traces(z).items()}
            consensus = lag_consensus_v2(summaries, seconds)
            if consensus['median_lag_s']:
                result['rate'] = 60 / consensus['median_lag_s']
            result.update(agreeing=consensus['features_within_10_percent_of_median'],
                          consistent=bool(consensus['consistent']),
                          reading=bool(consensus['consistent'] and tone_ok))
        self.latest = result
        self.log.append(result)
        return result


class LiveWindow:
    """The dial: a ring that moves with the signal, a circular chart of the last 40 s, and the rate."""

    def __init__(self, source, meter, max_seconds):
        import ctypes
        import tkinter as tk
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.source, self.meter, self.max_seconds = source, meter, max_seconds
        root = self.root = tk.Tk()
        side = int(min(root.winfo_screenheight() * 0.80, root.winfo_screenwidth() * 0.80))
        side -= side % 2
        self.side = s = side
        root.title('Live breathing meter')
        root.configure(bg=look.hex_colour(look.BG))
        root.geometry(f'{s}x{s}+{(root.winfo_screenwidth() - s) // 2}+{max(0, (root.winfo_screenheight() - s) // 2 - 30)}')
        root.resizable(False, False)
        canvas = self.canvas = tk.Canvas(root, width=s, height=s, bg=look.hex_colour(look.BG), highlightthickness=0)
        canvas.pack()
        self.plate = tk.PhotoImage(data=look.render_plate(s, 0.4)[0], format='ppm')
        canvas.create_image(0, 0, anchor='nw', image=self.plate)
        self.cx, self.cy, self.unit = s / 2, s * look.DIAL_CY, max(1.0, s / 640)
        brass, dim = look.hex_colour(look.BRASS), look.hex_colour(look.BRASS_DIM)
        self.chart = canvas.create_line(0, 0, 0, 0, fill=dim, width=max(2, round(1.6 * self.unit)), state='hidden')
        self.halo = canvas.create_oval(0, 0, 0, 0, outline=dim, width=max(1, round(self.unit)))
        self.disc = canvas.create_oval(0, 0, 0, 0, fill=look.hex_colour(look.EMBER), outline=brass,
                                       width=max(3, round(3.2 * self.unit)))
        self.pen = canvas.create_oval(0, 0, 0, 0, fill=brass, outline=look.hex_colour(look.BG),
                                      width=max(2, round(2 * self.unit)), state='hidden')
        self.ring_r = 0.185 * s

        def text(x, y, size, font=look.LIGHT_FONT, fill=look.MUTED, anchor='center', content=''):
            return canvas.create_text(x * s, y * s, text=content, fill=fill, anchor=anchor,
                                      font=(font, -max(8, round(size * s))))

        text(0.045, 0.047, 0.0165, anchor='w', content=look.spaced('LIVE BREATHING METER'))
        text(0.955, 0.047, 0.0165, anchor='e', content=look.spaced('ESC  STOP'))
        self.headline = text(0.5, 0.079, 0.046, font=look.HEAD_FONT, fill=look.BONE)
        self.small = text(0.5, 0.150, 0.0185)
        self.number = text(0.5, look.DIAL_CY - 0.012, 0.088, font=look.HEAD_FONT, fill=look.BONE)
        text(0.5, look.DIAL_CY + 0.052, 0.0150, content=look.spaced('BREATHS / MIN'))
        self.direction = text(0.5, look.DIAL_CY + 0.092, 0.0240, font=look.HEAD_FONT)
        self.values = {}
        for x, label in ((0.2333, 'AGREEMENT'), (0.5, 'TONE'), (0.7667, 'ELAPSED')):
            text(x, 0.920, 0.0155, content=look.spaced(label))
            self.values[label] = text(x, 0.951, 0.030, font=look.HEAD_FONT, fill=look.BONE)
        self.shown = {}
        self.started = time.perf_counter()
        self.next_analysis, self.frames, self.slowest_frame_ms = 0.0, 0, 0.0
        root.bind('<Escape>', lambda _event: root.destroy())

        def failed(kind, value, trace):              # an error in the display ends the session, visibly
            import traceback
            traceback.print_exception(kind, value, trace)
            root.destroy()

        root.report_callback_exception = failed
        root.update()
        try:
            handle = ctypes.windll.user32.GetParent(root.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 20, ctypes.byref(ctypes.c_int(1)), 4)
        except Exception:
            pass
        root.lift()
        root.focus_force()

    def put(self, item, content, fill=None):
        if self.shown.get(item) != (content, fill):
            self.shown[item] = (content, fill)
            self.canvas.itemconfigure(item, text=content, **({'fill': fill} if fill else {}))

    def frame(self):
        frame_start = self.source.alive = time.perf_counter()
        if frame_start - self.started >= self.max_seconds:
            self.root.destroy()
            return
        while True:
            try:
                self.meter.feed(self.source.queue.get_nowait())
            except queue.Empty:
                break
        if self.meter.elapsed >= self.next_analysis and not self.meter.busy:
            self.next_analysis = self.meter.elapsed + 1.0
            self.meter.busy = True                     # the rate is worked out beside the display, not in it

            def work():
                try:
                    self.meter.analyse()
                finally:
                    self.meter.busy = False

            threading.Thread(target=work, daemon=True).start()
        self.meter.update_direction()
        self.draw()
        self.frames += 1
        if self.frames > 30:                           # ignore start-up
            self.slowest_frame_ms = max(self.slowest_frame_ms, 1000 * (time.perf_counter() - frame_start))
        self.root.after(FRAME_MS, self.frame)

    def draw(self):
        s, canvas, meter = self.side, self.canvas, self.meter
        elapsed, m = meter.elapsed, meter.latest
        agree = '—' if not m or m['agreeing'] is None else f"{m['agreeing']}  /  5"
        number, colour = '—  —', look.MUTED
        if not m or elapsed < FIRST_S:
            headline = 'LISTENING'
            small = f'SIT CLOSE AND STILL  /  FIRST READING IN {max(1, math.ceil(FIRST_S - elapsed))} S'
        elif not m['tone_ok']:
            headline, small = 'TONE TOO WEAK', 'MOVE CLOSER TO THE SCREEN'
        elif m['reading']:
            headline, number, colour = 'READING', f"{m['rate']:.1f}", look.BONE
            small = f"{m['agreeing']} OF 5 SIGNALS AGREE"
            if m['rate'] > SUSPECT_ABOVE:
                small += '  /  FAST: TREAT WITH CAUTION'
        else:
            headline = 'NO READING'
            small = f"UNCONFIRMED  /  {m['agreeing']} OF 5 SIGNALS AGREE"
            if m['rate']:
                number = f"{m['rate']:.1f}"
        self.put(self.headline, look.spaced(headline))
        self.put(self.small, look.spaced(small))
        self.put(self.number, number, colour)
        guess = meter.guess
        if m and m['reading']:
            self.put(self.direction, look.spaced({'in': 'GUESS: IN', 'out': 'GUESS: OUT'}.get(guess, 'NOT SURE')),
                     {'in': look.hex_colour(look.BRASS), 'out': look.BONE}.get(guess, look.MUTED))
        else:
            self.put(self.direction, '', look.MUTED)
        ring = look.hex_colour(look.BRASS_DIM if guess == 'out' else look.BRASS)      # as in the guided session
        if self.shown.get('ring') != ring:
            self.shown['ring'] = ring
            canvas.itemconfigure(self.disc, outline=ring)
        self.put(self.values['AGREEMENT'], agree)
        self.put(self.values['TONE'], '—' if not m else f"{max(m['tone_db']):.0f}  DB")
        self.put(self.values['ELAPSED'], f'{int(elapsed) // 60} : {int(elapsed) % 60:02d}')

        target = 0.185 * s
        trace = meter.trace()
        if trace is not None:
            keep = trace[0] > trace[0][-1] - (CHART_LAP_S - 4)                  # leave a gap ahead of the pen
            times = trace[0][keep]
            swing = np.clip(trace[1][keep] / TRACE_FULL_SCALE, -1, 1)
            angle = 2 * np.pi * (times % CHART_LAP_S) / CHART_LAP_S
            radius = (look.R_TRACK + 0.018 * swing) * s            # stays clear of the texts and the strip
            points = np.column_stack([self.cx + radius * np.sin(angle), self.cy - radius * np.cos(angle)])
            canvas.coords(self.chart, *points.ravel().tolist())
            dot = 0.0095 * s
            canvas.coords(self.pen, points[-1, 0] - dot, points[-1, 1] - dot, points[-1, 0] + dot, points[-1, 1] + dot)
            canvas.itemconfigure(self.chart, state='normal')
            canvas.itemconfigure(self.pen, state='normal')
            target = (0.185 + 0.06 * float(swing[-1])) * s
        self.ring_r += (target - self.ring_r) * 0.6           # follows within a frame or two
        for item, r in ((self.disc, self.ring_r), (self.halo, self.ring_r + 0.016 * s)):
            canvas.coords(item, self.cx - r, self.cy - r, self.cx + r, self.cy + r)

    def run(self):
        self.source.alive = time.perf_counter()
        self.root.after(0, self.frame)
        self.root.mainloop()
        seconds = max(time.perf_counter() - self.started, 1e-6)
        return {'frames_per_second': round(self.frames / seconds, 1), 'slowest_frame_ms': round(self.slowest_frame_ms, 1)}


def save(meter, source, label, held, started_utc, display):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = 'live-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    readings = [r for r in meter.log if r['reading']]
    report = {'utc_start': started_utc, 'kind': 'live_meter', 'label': label, 'duration_s': meter.elapsed,
              'carriers_hz': CARRIERS, 'output_peak_dbfs_per_carrier': float(20 * np.log10(LEVEL)),
              'speaker_volume': held, 'audio_status_events': source.status_events,
              'audio_block_ms': 1000 * BLOCK / FS, 'reported_latency_ms_in_out': source.latency_ms,
              'display': display,
              'window_s': WINDOW_S, 'first_reading_after_s': FIRST_S, 'tone_ok_threshold_db': TONE_OK_DB,
              'seconds_analysed': len(meter.log), 'seconds_with_reading': len(readings),
              'median_reading': float(np.median([r['rate'] for r in readings])) if readings else None,
              'timeline': meter.log,
              'direction_guess': {'columns': ['t', 'turning_rad', 'guess'], 'rows': meter.direction_log,
                                  'note': 'Experimental. Lags the breath by about half a second. No reference.'},
              'notes': ['No reference for the true breathing rate unless the label says so.',
                        'Same rule as the guided sessions, applied to a rolling window.',
                        'No raw microphone audio is saved.']}
    (OUT_DIR / (stem + '.json')).write_text(json.dumps(report, indent=2), encoding='utf-8')
    np.savez_compressed(OUT_DIR / (stem + '-features.npz'),
                        **{f'iq_{carrier}': meter.smooth(carrier) for carrier in CARRIERS})
    return OUT_DIR / (stem + '.json'), report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--label', default='')
    parser.add_argument('--volume', type=float, default=DEFAULT_VOLUME,
                        help='Speaker volume in percent while running; the old volume is restored afterwards.')
    parser.add_argument('--max-minutes', type=float, default=10.0)
    parser.add_argument('--block-ms', type=int, default=10, choices=[10, 20, 50, 100],
                        help='Audio chunk length. Smaller is more immediate; raise it if glitches are reported.')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--no-window', action='store_true', help='Only with --dry-run.')
    parser.add_argument('--seconds', type=int, default=60, help='Length of the --no-window self-test.')
    args = parser.parse_args()
    if args.no_window and not args.dry_run:
        parser.error('--no-window is only for --dry-run.')
    global BLOCK
    BLOCK = 48 * args.block_ms
    meter = Meter()

    if args.dry_run and args.no_window:
        print('DRY RUN: no sound, no microphone, no window. Made-up breathing at 13 per minute.')
        source, hits = Synthetic(), []
        for second in range(args.seconds):
            for _ in range(FS // BLOCK):
                meter.feed(source.block())
                meter.update_direction()
                if meter.guess and (not hits or hits[-1][0] != meter.direction_log[-1][0]):
                    when = meter.direction_log[-1][0]
                    hits.append((when, (meter.guess == 'in') == source.breathing_in(when - TURN_LOOK_S / 2)))
            result = meter.analyse()
            if second == args.seconds - 1:
                times, values = meter.trace()
                print(f'  line: {len(times)} points, newest point {1000 * (meter.elapsed - times[-1]):.0f} ms behind the newest sound')
                if hits:
                    print(f'  in/out guess on the made-up signal: {100 * sum(ok for _, ok in hits) / len(hits):.0f} % right '
                          f'over {len(hits)} guesses')
            if result and (second + 1) % 5 == 0:
                rate = '-' if result['rate'] is None else f"{result['rate']:.1f}"
                print(f"  {second + 1:3d} s   rate {rate:>5}   agree {result['agreeing']}   "
                      f"{'READING' if result['reading'] else 'no reading':10}   tone {max(result['tone_db']):.1f} dB "
                      f"on {result['carrier_hz'] / 1000:g} kHz")
        return

    started_utc = datetime.now(timezone.utc).isoformat()
    if args.dry_run:
        print('DRY RUN: no sound, no microphone. Made-up breathing at 13 per minute.', flush=True)
        source = Synthetic()
        window = LiveWindow(source, meter, args.max_minutes * 60)
        source.start()
        try:
            print('  display:', window.run())
        finally:
            source.stop()
        return

    source = Engine()
    window = LiveWindow(source, meter, args.max_minutes * 60)       # drawn before any sound starts
    print('LIVE METER STARTING. Esc stops it.', flush=True)
    with speaker_volume.hold(args.volume) as held:
        try:
            source.start()
            display = window.run()
        finally:
            source.stop()
    print('LIVE METER STOPPED. Sound off.', flush=True)
    path, report = save(meter, source, args.label, held, started_utc, display)
    print(f"  ran {report['duration_s']:.0f} s, {report['seconds_with_reading']} of {report['seconds_analysed']} "
          f"seconds had a reading" + ('' if report['median_reading'] is None
                                      else f", median {report['median_reading']:.1f} per minute"))
    print(f"  audio glitches: {report['audio_status_events']}   chunk {report['audio_block_ms']:.0f} ms   "
          f"reported latency in/out {report['reported_latency_ms_in_out']} ms   display {report['display']}")
    print('REPORT:', path)


if __name__ == '__main__':
    main()
