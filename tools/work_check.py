"""A short fatigue check that can run while the person carries on working.

No breathing exercise and nothing to follow: the quiet tones play, the microphone listens for the
breathing rhythm, and the webcam counts blinks, for about 90 seconds. Run it twice, half an hour
apart, and `fatigue_summary.py compare` says whether the signs moved towards more tired or less.

**The person being measured is told it is running.** A small panel stays on screen for the whole
check, saying that the camera is on and that no pictures are kept, and Esc stops it at once. This is
deliberate: measuring someone's face and breathing without their knowledge is not something this
tool does, and in the EU a hidden camera check on a worker would need a lawful basis the panel
makes plain. Measuring yourself, or someone who has agreed, is what it is for.

Saved per check: the breathing measurements, the blink measurements, and the self-rating. No picture
or video, and no raw audio, is ever saved.

  work_check.py --person A              90-second check, panel on screen
  work_check.py --person A --seconds 120
  work_check.py --person A --ask-rating also ask how they feel (normally rated once, at the start)
  work_check.py --no-eyes               breathing only, no camera
  work_check.py --keep-volume           do not touch the speaker volume (the tone may be too weak)
  work_check.py --dry-run               no sound, no microphone, no camera: made-up signals
"""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
import argparse
import json
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pacer_window as look
import speaker_volume
from acoustic_breath_trial import feature_traces, lag_consensus_v2, spectral_summary
from eye_analysis import KSS, analyse_eyes, describe, record_of, synthetic_minute
from guided_breathing import CARRIERS, DEFAULT_VOLUME, TONE_OK_DB
from live_meter import Engine, Meter, Synthetic

OUT_DIR = Path(__file__).resolve().parent.parent / 'experiments' / 'watch'
SKIP_S = 5.0            # the first seconds, while the tone fades in and the person settles
DEFAULT_SECONDS = 90


def final_breathing(meter, skip_s=SKIP_S):
    """The same rule as the guided sessions, applied once to the whole check."""
    levels, smooth = {}, {}
    for carrier in CARRIERS:
        z = meter.smooth(carrier)
        smooth[carrier] = z
        times = np.arange(len(z)) / 20
        on = times >= skip_s
        levels[carrier] = (20 * np.log10(np.maximum(np.median(abs(z[on]), axis=0), 1e-12))).tolist() \
            if on.sum() else [-200.0, -200.0]
    chosen = max(CARRIERS, key=lambda carrier: max(levels[carrier]))
    z = smooth[chosen]
    times = np.arange(len(z)) / 20
    use = times >= skip_s
    tone_ok = bool(max(levels[chosen]) >= TONE_OK_DB)
    out = {'carriers_hz': CARRIERS, 'carrier_levels_db': {str(c): levels[c] for c in CARRIERS},
           'analysed_carrier_hz': chosen, 'tone_level_db': levels[chosen], 'tone_level_ok': tone_ok,
           'tone_ok_threshold_db': TONE_OK_DB, 'analysed_seconds': 0.0,
           'estimated_breaths_per_minute': None, 'features_agreeing': 0, 'reading_given': False}
    if use.sum() < 20 * 20:                      # under 20 seconds of signal: not worth analysing
        out['problem'] = 'too short to measure breathing'
        return out, smooth
    seconds = float(times[use][-1] - times[use][0])
    summaries = {name: spectral_summary(trace) for name, trace in feature_traces(z[use]).items()}
    consensus = lag_consensus_v2(summaries, seconds)
    rate = None if consensus['median_lag_s'] is None else 60 / consensus['median_lag_s']
    out.update(analysed_seconds=seconds, estimated_breaths_per_minute=rate,
               features_agreeing=consensus['features_within_10_percent_of_median'],
               reading_given=bool(consensus['consistent'] and tone_ok),
               feature_lags_s=consensus['feature_lags_s'])
    return out, smooth


class Panel:
    """A small panel in the corner: it says a check is running, and Esc stops it.

    It is deliberately plain and always on top, so the person being measured cannot miss it while
    they work. It carries no result, so it cannot distract with a number.
    """

    def __init__(self, seconds, with_camera):
        import ctypes
        import tkinter as tk
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.seconds, self.stopped = seconds, False
        root = self.root = tk.Tk()
        scale = max(1.0, root.winfo_screenwidth() / 1920)
        w, h = int(430 * scale), int(104 * scale)
        root.title('Fatigue check')
        root.configure(bg=look.hex_colour(look.BG))
        root.geometry(f'{w}x{h}+{root.winfo_screenwidth() - w - int(24 * scale)}+{int(24 * scale)}')
        root.resizable(False, False)
        root.attributes('-topmost', True)
        canvas = self.canvas = tk.Canvas(root, width=w, height=h, bg=look.hex_colour(look.BG), highlightthickness=0)
        canvas.pack()
        unit = max(1.0, w / 430)
        canvas.create_rectangle(0, 0, w, int(3 * unit), fill=look.hex_colour(look.BRASS), outline='')

        def text(x, y, size, content='', font=look.LIGHT_FONT, fill=look.MUTED, anchor='w'):
            return canvas.create_text(x * w, y * h, text=content, fill=fill, anchor=anchor,
                                      font=(font, -max(8, round(size * w))))

        text(0.045, 0.30, 0.044, look.spaced('FATIGUE CHECK'), font=look.HEAD_FONT, fill=look.BONE)
        self.clock = text(0.955, 0.30, 0.044, '', font=look.HEAD_FONT, fill=look.BONE, anchor='e')
        text(0.045, 0.60, 0.027,
             look.spaced('CAMERA ON  /  NO PICTURES ARE KEPT' if with_camera else 'MICROPHONE ON'))
        text(0.045, 0.83, 0.027, look.spaced('BREATHE AS USUAL  /  CARRY ON WORKING  /  ESC STOPS IT'))
        self.shown = None
        root.bind('<Escape>', self.stop)
        root.protocol('WM_DELETE_WINDOW', self.stop)
        root.update()
        try:
            handle = ctypes.windll.user32.GetParent(root.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 20, ctypes.byref(ctypes.c_int(1)), 4)
        except Exception:
            pass

    def stop(self, _event=None):
        self.stopped = True
        self.root.destroy()

    def run(self, pump):
        """Count down, calling pump() each frame to keep the sound moving. False if stopped early."""
        started = time.perf_counter()

        def frame():
            left = self.seconds - (time.perf_counter() - started)
            if left <= 0:
                self.root.destroy()
                return
            pump()
            shown = f'{int(left) // 60} : {int(left) % 60:02d}'
            if shown != self.shown:
                self.shown = shown
                self.canvas.itemconfigure(self.clock, text=shown)
            self.root.after(16, frame)

        self.root.after(0, frame)
        self.root.mainloop()
        return not self.stopped


def ask_kss():
    print('Before the check: how do you feel right now?')
    for number, words in KSS.items():
        print(f'  {number}  {words}')
    while True:
        answer = input('Type a number from 1 to 9 and press Enter: ').strip()
        if answer in list('123456789'):
            return int(answer)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--person', default='', help='Short name, to keep one person\'s checks together.')
    parser.add_argument('--label', default='', help='What they were doing, e.g. "writing a report".')
    parser.add_argument('--seconds', type=int, default=DEFAULT_SECONDS)
    parser.add_argument('--kss', type=int, choices=range(1, 10), default=None,
                        help='Self-rating 1 (extremely alert) to 9 (very sleepy). Normally left out: it is '
                             'given once, in the opening exercise.')
    parser.add_argument('--ask-rating', action='store_true',
                        help='Ask for the self-rating at this check too. Off by default.')
    parser.add_argument('--no-eyes', action='store_true', help='Breathing only: the camera stays off.')
    parser.add_argument('--camera', type=int, default=0)
    parser.add_argument('--exposure', type=float, default=None,
                        help='Fixed camera exposure, e.g. -6, when camera_check.py recommends it.')
    parser.add_argument('--volume', type=float, default=DEFAULT_VOLUME)
    parser.add_argument('--keep-volume', action='store_true',
                        help='Leave the speaker volume alone. The tone may then be too weak to measure.')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    eyes_wanted = not args.no_eyes
    if args.seconds < 40:
        parser.error('A check needs at least 40 seconds to measure breathing.')

    if args.dry_run:
        print('DRY RUN: no sound, no microphone, no camera. Made-up signals only.', flush=True)
        meter, source = Meter(), Synthetic()
        for _ in range(args.seconds * 100 * 480 // 480):
            meter.feed(source.block())
        breathing, smooth = final_breathing(meter)
        eyes = analyse_eyes(*synthetic_minute('alert', args.seconds)) if eyes_wanted else None
        kss = args.kss
        completed, held, started_utc = True, None, datetime.now(timezone.utc).isoformat()
    else:
        # The self-rating is given once, in the opening exercise. Asking it at every check would
        # anchor the person on their last answer and interrupt what they are doing.
        kss = args.kss if args.kss is not None else (ask_kss() if args.ask_rating else None)
        print(f'CHECK STARTING: {args.seconds} seconds. A panel stays in the corner; Esc stops it.', flush=True)
        if eyes_wanted:
            print('The camera is on for the check. No picture is kept.', flush=True)
        if not args.keep_volume:
            print(f'The speaker volume goes to {args.volume:.0f} % for the check and back afterwards.', flush=True)
        meter, source = Meter(capacity_s=args.seconds + 60), Engine()
        panel = Panel(args.seconds, eyes_wanted)                   # drawn before any sound starts
        camera, eye_file, eye_trace = None, None, None
        started_utc = datetime.now(timezone.utc).isoformat()
        hold = speaker_volume.hold(args.volume) if not args.keep_volume else None
        held = hold.__enter__() if hold else None
        try:
            source.start()
            clock0 = time.time()
            if eyes_wanted:
                handle, eye_file = tempfile.mkstemp(suffix='.npz')
                os.close(handle)
                camera = subprocess.Popen(
                    [sys.executable, str(Path(__file__).with_name('eye_minute.py')), '--child',
                     '--record-from', repr(clock0), '--seconds', str(args.seconds),
                     '--camera', str(args.camera), '--out', eye_file]
                    + ([] if args.exposure is None else [f'--exposure={args.exposure:g}']),
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW)

            def pump():
                while True:
                    try:
                        meter.feed(source.queue.get_nowait())
                    except Exception:
                        break

            completed = panel.run(pump)
            pump()
        finally:
            source.stop()
            if camera is not None:
                try:
                    camera.wait(timeout=20 if completed else 0.1)
                except subprocess.TimeoutExpired:
                    camera.kill()                                  # this also switches the camera off
                    camera.wait()
            if hold:
                hold.__exit__(None, None, None)
        print('CHECK FINISHED. Sound off' + (', camera off.' if eyes_wanted else '.'), flush=True)
        if eye_file is not None:
            try:
                with np.load(eye_file) as saved:
                    eye_trace = {'time_s': saved['clock_s'] - clock0, 'ear_left': saved['ear_left'],
                                 'ear_right': saved['ear_right'], 'error': str(saved['error'])}
            except (OSError, ValueError, KeyError) as problem:
                eye_trace = {'time_s': np.array([]), 'error': f'the camera program gave no data ({problem})'}
            finally:
                os.unlink(eye_file)
        if not completed:
            print('Stopped early: nothing saved.')
            return
        breathing, smooth = final_breathing(meter)
        eyes = None
        if eyes_wanted:
            eyes = ({'reading_given': False, 'problems': [eye_trace['error'] or 'the camera gave no pictures']}
                    if eye_trace['error'] or not len(eye_trace['time_s'])
                    else analyse_eyes(eye_trace['time_s'], (eye_trace['ear_left'] + eye_trace['ear_right']) / 2))

    rate = breathing['estimated_breaths_per_minute']
    report = {'utc': started_utc, 'kind': 'work_check', 'person': args.person, 'label': args.label,
              'duration_s': args.seconds, 'self_rating_kss': kss, 'speaker_volume': held,
              # Compare checks only when these are the same: another camera shifts the blink numbers.
              'camera': {'index': args.camera, 'exposure': args.exposure} if eyes_wanted else None,
              'audio_status_events': 0 if args.dry_run else source.status_events,
              'breathing': breathing, 'eyes': eyes or {},
              # The comparison reads this, the same shape the guided sessions save.
              'breathing_check': {'natural_breaths_per_minute': rate if breathing['reading_given'] else None,
                                  'unconfirmed_estimate': rate if not breathing['reading_given'] else None},
              'notes': ['Natural breathing, no pacing: the rate has nothing to check it against.',
                        'The person was told the check was running; a panel was on screen throughout.',
                        'No picture, no video and no raw audio is saved.',
                        'The fatigued-to-energised value uses anchors from published studies on other '
                        'equipment; it has not been validated here.']}
    print(f"  breathing: {'-' if rate is None else format(rate, '.1f') + '/min'}   "
          f"{breathing['features_agreeing']}/5 agree   "
          f"{'READING' if breathing['reading_given'] else 'no reading'}   "
          f"tone {max(breathing['tone_level_db']):.1f} dB")
    if eyes is not None:
        print('\n'.join(describe(eyes)))
    print('  self-rating: ' + ('not asked' if kss is None else f'{kss} ({KSS[kss]})'))
    if args.dry_run:
        return
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = 'check-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    (OUT_DIR / (stem + '.json')).write_text(json.dumps(report, indent=2), encoding='utf-8')
    arrays = {f'iq_{carrier}': smooth[carrier] for carrier in CARRIERS}
    if eye_trace and len(eye_trace['time_s']):
        arrays.update(eye_time_s=eye_trace['time_s'], eye_ear_left=eye_trace['ear_left'],
                      eye_ear_right=eye_trace['ear_right'])
    np.savez_compressed(OUT_DIR / (stem + '-features.npz'), **arrays)
    print('REPORT:', OUT_DIR / (stem + '.json'))
    print('Run it again later, then: fatigue_summary.py compare'
          + (f' --person {args.person}' if args.person else ''))
    record_of(report)            # fails loudly here rather than in the comparison


if __name__ == '__main__':
    main()
