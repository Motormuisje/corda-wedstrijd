"""Live breathing meter with sweeping tones: adds distance, to tell breathing in from breathing out.

Same window, rate rule and volume handling as live_meter.py. The sound is different: instead of
three steady tones, a sweep from 19 to 22.5 kHz that repeats every 10 ms. The three proven tones
are part of that sweep, so the breathing RATE is worked out exactly as before. The other tones make
it possible to separate echoes by how far they travelled (steps of about 5 cm), so the in/out guess
can listen to the distance where something moves instead of to the whole room at once.

EXPERIMENTAL: the in/out guess. It is scored against a paced first part (BREATHE IN / BREATHE OUT
in the headline), so every run says how often it was right. 50 % is a coin flip.

Stores only low-rate echo measurements, never raw audio.

  sweep_meter.py                        paced check of 70 s, then natural breathing until Esc
  sweep_meter.py --no-check             no paced part
  sweep_meter.py --empty                nobody in the chair: same run, marked as a control
  sweep_meter.py --dry-run              window on a made-up room: no sound, no microphone
  sweep_meter.py --dry-run --no-window  silent self-test
"""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
import argparse
import json
import math
from datetime import datetime, timezone
import numpy as np
import live_meter as lm
import speaker_volume
from acoustic_breath_trial import FS, LEVEL
from guided_breathing import CARRIERS, DEFAULT_VOLUME

N = 480                                             # one sweep: 10 ms
LINES = np.arange(19000, 22501, 100)                # every tone is a whole number of cycles per sweep
BINS = LINES // 100
LINE_LEVEL = np.where(np.isin(LINES, CARRIERS), LEVEL, 0.6 * LEVEL)      # proven tones at their tested level
SOUND = 343.0
EXTRA_PATH_M = np.arange(0.20, 2.60, 0.05)          # path beyond the direct sound; half of this is distance
CHECK_START_S, CHECK_END_S, CHECK_RATE, CHECK_IN = 5.0, 75.0, 10.0, 0.4
FIT, LOOK = 8 * 20, 20                              # 8 s to find the still part, 1 s to watch it turn


def sweep_block():
    """One period of the sweep. Built from tones inside 19-22.5 kHz only, so there is no click to hear."""
    k = np.arange(len(LINES))
    phase = -np.pi * k * k / len(LINES)             # quadratic phase = the tones take turns, like a sweep
    t = np.arange(N) / FS
    return (LINE_LEVEL[:, None] * np.sin(2 * np.pi * LINES[:, None] * t + phase[:, None])).sum(axis=0)


SENT = np.fft.rfft(sweep_block())[BINS]


class SweepEngine(lm.Engine):
    def __init__(self):
        super().__init__()
        self.out_block = np.repeat(np.tile(sweep_block(), lm.BLOCK // N)[:, None], 2, axis=1).astype(np.float32)


class SyntheticRoom(lm.Synthetic):
    """Made-up room: direct sound, a wall, and a chest at 55 cm moving 4 mm each way."""

    def __init__(self):
        super().__init__(CHECK_RATE)

    def block(self):
        t = (self.sample + np.arange(lm.BLOCK)) / FS
        self.sample += lm.BLOCK
        phase = -np.pi * np.arange(len(LINES)) ** 2 / len(LINES)
        chest = 1.10 - 2 * 0.004 * np.array([shown_size(x) for x in t[::48]]).repeat(48)[:len(t)]
        out = []
        for shift in (0.0, 0.03):
            total = np.zeros(len(t))
            for strength, path in ((0.08, 0.10 + shift), (0.02, 1.9 + shift), (0.012, chest + shift)):
                total += strength * (LINE_LEVEL[:, None] * np.sin(
                    2 * np.pi * LINES[:, None] * (t - path / SOUND) + phase[:, None])).sum(axis=0)
            out.append(total)
        return (np.stack(out, axis=1) + 4e-6 * self.rng.standard_normal((len(t), 2))).astype(np.float32)


def check_phase(t):
    return ((t - CHECK_START_S) * CHECK_RATE / 60) % 1


def shown_in(t):
    return check_phase(t) < CHECK_IN


def shown_size(t):
    p = check_phase(t)
    x = p / CHECK_IN if p < CHECK_IN else 1 - (p - CHECK_IN) / (1 - CHECK_IN)
    return 0.5 - 0.5 * math.cos(math.pi * x)


def split_by_distance(h):
    """h: (time, tones, microphones). Returns (time, distances, microphones), distances beyond the direct sound."""
    taper = np.hanning(len(LINES) + 2)[1:-1]
    grid = np.arange(0, 0.010, 0.00002)
    out = []
    for mic in range(h.shape[2]):
        profile = abs(np.exp(2j * np.pi * np.outer(grid, LINES)) @ (taper * h[:, :, mic].mean(axis=0)))
        delays = grid[int(np.argmax(profile))] + EXTRA_PATH_M / SOUND
        out.append(h[:, :, mic] @ (taper[:, None] * np.exp(2j * np.pi * np.outer(LINES, delays))))
    return np.stack(out, axis=2)


def turning_by_distance(h):
    """In/out signal from the last FIT samples: positive = something is coming closer.

    Every distance gets the same treatment as echo_turning (fit a circle, see how far the moving part
    turned in the last second). Distances count by how much they move, so the chest dominates and the
    wall does not. Returns (turning in radians, distance in metres of the strongest movement).
    """
    z = split_by_distance(h[-FIT:])
    z = z.reshape(len(z), -1)
    mean = z.mean(axis=0)
    c = z - mean
    x, y = c.real, c.imag
    q = x * x + y * y
    sxx, syy, sxy = (x * x).mean(0), (y * y).mean(0), (x * y).mean(0)
    det = sxx * syy - sxy ** 2 + 1e-30
    bx, by = (x * q).mean(0), (y * q).mean(0)
    cx, cy = (bx * syy - by * sxy) / det / 2, (by * sxx - bx * sxy) / det / 2
    radius = np.sqrt(q.mean(0) + cx ** 2 + cy ** 2)
    moving = c[-LOOK - 1:] - (cx + 1j * cy)
    turned = np.angle(moving[1:] * moving[:-1].conj()).sum(axis=0)
    movement = q.mean(0)
    weight = movement ** 2 * np.minimum(1.0, np.sqrt(movement) / radius)      # squared: the main mover leads
    per_distance = movement.reshape(len(EXTRA_PATH_M), -1).sum(axis=1)
    return float((weight * turned).sum() / (weight.sum() + 1e-30)), float(EXTRA_PATH_M[per_distance.argmax()] / 2)


class SweepMeter(lm.Meter):
    def __init__(self, capacity_s=900):
        super().__init__(capacity_s)
        self.h = np.zeros((capacity_s * 20 + 20, len(LINES), 2), dtype=np.complex64)      # 20 per second
        self.h_count, self.partial, self.partial_n = 0, np.zeros((len(LINES), 2), complex), 0
        self.distance_m = None

    def feed(self, block):
        super().feed(block)
        for chunk in block.reshape(-1, N, 2):
            self.partial += np.fft.rfft(chunk, axis=0)[BINS] / SENT[:, None]
            self.partial_n += 1
            if self.partial_n == 5 and self.h_count < len(self.h):
                self.h[self.h_count] = self.partial / 5
                self.h_count += 1
                self.partial[:] = 0
                self.partial_n = 0

    def update_direction(self):
        t = self.h_count / 20
        if self.h_count < FIT or (self.direction_log and t - self.direction_log[-1][0] < 0.05 - 1e-9):
            return
        self.turning, self.distance_m = turning_by_distance(self.h[self.h_count - FIT:self.h_count])
        sure = bool(self.latest and self.latest['reading'] and abs(self.turning) >= lm.TURN_CLEAR)
        self.guess = ('in' if self.turning > 0 else 'out') if sure else None
        self.direction_log.append((t, round(self.turning, 3), self.guess, round(self.distance_m, 3)))


class SweepWindow(lm.LiveWindow):
    """The same dial. During the paced check the headline is the instruction."""
    check = True

    def put(self, item, content, fill=None):
        if self.check and self.meter.elapsed < CHECK_END_S:
            t = self.meter.elapsed
            if item == self.headline:
                content = lm.look.spaced('GET READY' if t < CHECK_START_S
                                         else 'BREATHE IN' if shown_in(t) else 'BREATHE OUT')
            elif item == self.small:
                content = lm.look.spaced(f'FOLLOW THE WORDS  /  {math.ceil(CHECK_END_S - t)} S  /  THEN BREATHE AS YOU LIKE')
        super().put(item, content, fill)


def score(log):
    """How often the in/out signal matched the paced instruction. 50 % is a coin flip."""
    rows = [(r[1], shown_in(r[0] - LOOK / 40 - 0.1)) for r in log if CHECK_START_S + 8 <= r[0] < CHECK_END_S]
    if len(rows) < 100:
        return None
    turn, truth = np.array([r[0] for r in rows]), np.array([r[1] for r in rows])

    def balanced(k):
        if (k & truth).sum() < 10 or (k & ~truth).sum() < 10:
            return None
        return float(50 * (np.mean(turn[k & truth] > 0) + np.mean(turn[k & ~truth] <= 0)))

    clear = abs(turn) >= lm.TURN_CLEAR
    return {'percent_right': balanced(np.ones(len(turn), bool)), 'clear_share_percent': float(100 * clear.mean()),
            'percent_right_when_clear': balanced(clear)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--label', default='')
    parser.add_argument('--no-check', action='store_true')
    parser.add_argument('--empty', action='store_true', help='Nobody in the chair: a control run.')
    parser.add_argument('--volume', type=float, default=DEFAULT_VOLUME)
    parser.add_argument('--max-minutes', type=float, default=8.0)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--no-window', action='store_true', help='Only with --dry-run.')
    args = parser.parse_args()
    if args.no_window and not args.dry_run:
        parser.error('--no-window is only for --dry-run.')
    meter = SweepMeter()

    if args.no_window:
        print('DRY RUN: no sound, no microphone, no window. Made-up room, chest at 55 cm, 10 breaths per minute.')
        source = SyntheticRoom()
        for second in range(int(CHECK_END_S)):
            for _ in range(FS // lm.BLOCK):
                meter.feed(source.block())
                meter.update_direction()
            result = meter.analyse()
        print(f"  rate {result['rate']:.1f}   agree {result['agreeing']}   reading {result['reading']}   "
              f"tone {max(result['tone_db']):.1f} dB")
        print(f'  strongest movement at {100 * meter.distance_m:.0f} cm   in/out {score(meter.direction_log)}')
        return

    source = SyntheticRoom() if args.dry_run else SweepEngine()
    window = SweepWindow(source, meter, args.max_minutes * 60)
    window.check = not args.no_check
    if args.dry_run:
        print('DRY RUN: no sound, no microphone.', flush=True)
        source.start()
        try:
            print('  display:', window.run(), score(meter.direction_log))
        finally:
            source.stop()
        return

    started_utc = datetime.now(timezone.utc).isoformat()
    print('SWEEP METER STARTING. Esc stops it.', flush=True)
    with speaker_volume.hold(args.volume) as held:
        try:
            source.start()
            display = window.run()
        finally:
            source.stop()
    print('SWEEP METER STOPPED. Sound off.', flush=True)
    path, report = lm.save(meter, source, args.label, held, started_utc, display)
    report.update(kind='sweep_meter', sweep={'lines_hz': LINES.tolist(), 'line_level': LINE_LEVEL.tolist(), 'period_ms': 10},
                  empty_chair=args.empty, paced_check=None if args.no_check else {
                      'start_s': CHECK_START_S, 'end_s': CHECK_END_S, 'breaths_per_minute': CHECK_RATE,
                      'inhale_fraction': CHECK_IN, 'score': score(meter.direction_log)})
    report['direction_guess']['columns'].append('distance_m')
    path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    np.savez_compressed(path.with_name(path.stem + '-sweep.npz'), h=meter.h[:meter.h_count], lines_hz=LINES)
    paced = [r for r in meter.log if r['agreeing'] is not None and r['t'] <= CHECK_END_S + 1]
    print(f"  ran {report['duration_s']:.0f} s   readings in {report['seconds_with_reading']} of "
          f"{report['seconds_analysed']} s   median {report['median_reading']}")
    if not args.no_check and paced:
        print(f"  at the end of the paced part: {paced[-1]['rate']} per minute (shown {CHECK_RATE:g}), "
              f"{paced[-1]['agreeing']}/5 agree, reading {paced[-1]['reading']}")
        print(f"  in/out against the paced part: {report['paced_check']['score']}")
    if meter.direction_log:
        print(f"  strongest movement at {100 * np.median([r[3] for r in meter.direction_log]):.0f} cm (middle value)")
    print(f"  audio glitches: {report['audio_status_events']}   display {display}")
    print('REPORT:', path)


if __name__ == '__main__':
    main()
