"""Guided breathing session: an on-screen pacer plus the quiet 21 kHz tone.

The circle grows (breathe in) and shrinks (breathe out) at a known pace, so each
block is a labelled example without a chest belt or counting. The last block is
free breathing. There are no audible cues. Stores only low-rate carrier
measurements, never raw microphone audio.

The label is the pace that was SHOWN, not a measurement of what the person did.

  guided_breathing.py                       full session (about 3.5 minutes)
  guided_breathing.py --paces 15,10,free    choose the blocks (breaths per minute)
  guided_breathing.py --dry-run             no sound, no microphone, synthetic signal
  guided_breathing.py --dry-run --no-window --block-seconds 30     silent self-test
  guided_breathing.py --eyes                also measure blinks with the webcam, all through

With --eyes the webcam runs for the whole exercise, alongside the breathing measurement, and the
free-breathing block lasts 60 seconds so the eyelid numbers and the natural breathing rate cover the
same minute. Blinks are counted per block as well as over the whole session. A self-rating of
sleepiness (Karolinska Sleepiness Scale) is asked before anything is measured. No picture is saved.
"""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
import argparse
import json
import math
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from acoustic_breath_trial import (CARRIER, FS, LEVEL, MIC_NAME, SPEAKER_NAME, extract_iq, feature_traces,
                                   lag_consensus_v2, spectral_summary)
from eye_analysis import KSS, analyse_eyes, breathing_check, describe, synthetic_minute
from pacer_window import PacerWindow
import speaker_volume

OUT_DIR = Path(__file__).resolve().parent.parent / 'experiments' / 'guided'
SETTLE_S, GAP_S, TAIL_S, SKIP_S = 10, 4, 3, 5
INHALE_FRACTION = 0.4
# Round 1 tone levels at the microphone were -67 to -77 dB; round 2 (unusable) -80 to -95 dB.
TONE_OK_DB = -79.0
# Three pitches at once. The level of a single pitch at the microphone swings by 10-20 dB with small
# changes in posture or screen angle (tone check 2026-12-12); the strongest of the three is analysed.
CARRIERS = [20000, 21000, 21500]
DEFAULT_VOLUME = 75.0
COUNT_FREE = False     # set by --count-free: ask the person to count during the free block
EYES = False           # set by --eyes: the webcam measures eyelids for the whole exercise
EYE_SECONDS = 60       # the free block is stretched to this length, so eyes and natural breathing share a minute


def make_schedule(paces, block_s, free_s=None):
    blocks, t = [], SETTLE_S
    for pace in paces:
        length = block_s if pace is not None or free_s is None else free_s
        blocks.append({'kind': 'free' if pace is None else 'paced', 'breaths_per_minute': pace,
                       'start_s': t, 'end_s': t + length})
        t += length + GAP_S
    return blocks, int(math.ceil(t - GAP_S + TAIL_S))


def earlier_free_rates(person):
    """Natural-breathing readings from this person's earlier sessions: their own usual rate."""
    rates = []
    for path in sorted(OUT_DIR.glob('guided-*.json')):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if data.get('person', '') == person:
            rates += [b['estimated_breaths_per_minute'] for b in data.get('blocks', [])
                      if b.get('kind') == 'free' and b.get('reading_given')]
    return rates


def audio_device(name, direction):
    import sounddevice as sd
    devices, hosts = sd.query_devices(), sd.query_hostapis()
    matches = [i for i, d in enumerate(devices) if d['name'] == name
               and hosts[d['hostapi']]['name'] == 'Windows WASAPI'
               and d['max_' + direction + '_channels'] >= 2]
    if len(matches) != 1:
        raise RuntimeError('Built-in audio device is not uniquely available: ' + name)
    return matches[0]


# Below this the tone is not reaching the microphone at all, rather than arriving weakly.
# Real sessions landed at -66 to -77 dB; a pitch that is simply not played reads about -140 dB.
TONE_ABSENT_DB = -95.0


def preflight(seconds=6.0):
    """Play the tones briefly and see whether they come back, before the exercise starts.

    The tone level swings 10 to 20 dB with posture and screen angle, and headphones remove it
    altogether, so a session can be worthless from the first second. This says so while it can
    still be fixed, instead of after three and a half minutes.
    """
    import sounddevice as sd
    total = int(round(seconds * FS))
    wave = sum(LEVEL * np.sin(2 * np.pi * carrier * np.arange(total) / FS) for carrier in CARRIERS)
    fade = int(0.1 * FS)
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fade))
    wave[:fade] *= ramp
    wave[-fade:] *= ramp[::-1]
    try:
        recording = sd.playrec(np.repeat(wave[:, None], 2, axis=1).astype(np.float32), samplerate=FS,
                               channels=2, dtype='float32',
                               device=(audio_device(MIC_NAME, 'input'), audio_device(SPEAKER_NAME, 'output')),
                               latency='high', blocking=True)
    except Exception as problem:
        return {'ok': False, 'state': 'no device', 'best_db': None,
                'message': f'The built-in speakers or microphone could not be opened ({problem}).\n'
                           '  With headphones plugged in or a Bluetooth speaker connected, Windows renames the\n'
                           '  built-in output and this check cannot find it. Disconnect them and try again.'}
    finally:
        sd.stop()
    levels = {}
    for carrier in CARRIERS:
        _t, _iq, ts, smooth = extract_iq(recording, carrier)
        on = (ts >= 1.0) & (ts < seconds - 1.0)
        levels[carrier] = float(max((20 * np.log10(np.maximum(np.median(abs(smooth[on]), axis=0), 1e-12))).tolist()))
    best = max(levels.values())
    out = {'ok': bool(best >= TONE_OK_DB), 'best_db': best, 'threshold_db': TONE_OK_DB,
           'levels_db': {str(c): levels[c] for c in CARRIERS}, 'state': 'ok'}
    if best < TONE_ABSENT_DB:
        out.update(state='absent', message=(
            f'The tone is not coming back at all ({best:.0f} dB).\n'
            '  The usual cause is headphones or a Bluetooth speaker: the tone then plays into them\n'
            '  instead of into the room, so there is no echo off your chest to measure.\n'
            '  Disconnect them, check the speakers are not muted, and try again.'))
    elif not out['ok']:
        out.update(state='weak', message=(
            f'The tone comes back too weakly ({best:.0f} dB; it needs {TONE_OK_DB:.0f} dB).\n'
            '  Sit closer and square to the screen, and try changing the screen angle a little.\n'
            '  A small change of posture moves this by 10 to 20 dB.'))
    return out


def blinks_per_block(eyes, trace_start_s, blocks):
    """Which blinks fell in which block. Paced blocks are not natural behaviour, so they are kept apart."""
    found = []
    for block in blocks:
        inside = [b for b in eyes.get('blinks', [])
                  if block['start_s'] <= trace_start_s + b['at_s'] < block['end_s']]
        long_ones = [c for c in eyes.get('long_closures', [])
                     if block['start_s'] <= trace_start_s + c['at_s'] < block['end_s']]
        seconds = block['end_s'] - block['start_s']
        found.append({'kind': block['kind'], 'breaths_per_minute': block['breaths_per_minute'],
                      'start_s': block['start_s'], 'end_s': block['end_s'], 'blink_count': len(inside),
                      'long_closure_count': len(long_ones),
                      'blinks_per_minute': 60 * (len(inside) + len(long_ones)) / seconds,
                      'mean_blink_duration_ms': float(np.mean([b['duration_ms'] for b in inside]))
                      if inside else None})
    return found


def ease(x):
    return 0.5 - 0.5 * math.cos(math.pi * min(max(x, 0.0), 1.0))


def pacer_state(t, blocks):
    """What the pacer shows at session time t: circle size (0..1), texts, stage and cycle phase."""
    state = {'size': 0.3, 'headline': 'SETTLE IN', 'small': '', 'stage': None, 'pace': None, 'phase': None,
             'inhale': False}
    camera_note = '  /  CAMERA ON' if EYES else ''
    if t < blocks[0]['start_s']:
        state['small'] = ('SIT CLOSE TO THE SCREEN'
                          + ('  /  CAMERA ON FOR THE WHOLE EXERCISE  /  NO PICTURES ARE KEPT' if EYES else '')
                          + f"  /  STARTING IN {math.ceil(blocks[0]['start_s'] - t)}")
        return state
    for index, block in enumerate(blocks):
        if t < block['start_s']:
            free = block['kind'] == 'free'
            state.update(size=0.0, headline='RELEASE' if free else 'NEW PACE',
                         small=('NEXT: BREATHE FREELY' if free else 'FOLLOW THE CIRCLE') + camera_note)
            return state
        if t < block['end_s']:
            state.update(stage=index, pace=block['breaths_per_minute'])
            if block['kind'] == 'free':
                state.update(size=0.5, headline='BREATHE FREELY',
                             small='COUNT YOUR BREATHS UNTIL THIS SCREEN CHANGES' if COUNT_FREE
                             else ('LOOK AT THE SCREEN AS USUAL  /  NO PICTURES ARE KEPT' if EYES
                                   else 'NO NEED TO FOLLOW ANYTHING'))
                return state
            period = 60 / block['breaths_per_minute']
            phase = ((t - block['start_s']) % period) / period
            inhale = phase < INHALE_FRACTION
            size = (ease(phase / INHALE_FRACTION) if inhale
                    else 1 - ease((phase - INHALE_FRACTION) / (1 - INHALE_FRACTION)))
            state.update(size=size, headline='BREATHE IN' if inhale else 'BREATHE OUT',
                         small='FOLLOW THE CIRCLE' + camera_note, phase=phase, inhale=inhale)
            return state
    state.update(headline='COMPLETE', small='THANK YOU')
    return state


def build_tone(total):
    output = np.zeros((FS * total, 2), dtype=np.float32)
    n = (total - 2) * FS
    wave = sum(LEVEL * np.sin(2 * np.pi * carrier * np.arange(n) / FS) for carrier in CARRIERS)
    fade = int(0.1 * FS)
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fade))
    wave[:fade] *= ramp
    wave[-fade:] *= ramp[::-1]
    output[FS:FS + n] = wave[:, None]
    return output


def synthetic_session(blocks, total):
    """Stand-in for the microphone: the tone, rippling in step with the pacer."""
    rng = np.random.default_rng(2)
    coarse_t = np.arange(total * 100) / 100
    size = np.empty(len(coarse_t))
    for i, t in enumerate(coarse_t):
        free = any(b['kind'] == 'free' and b['start_s'] <= t < b['end_s'] for b in blocks)
        size[i] = 0.5 + 0.5 * math.sin(2 * math.pi * 0.22 * t) if free else pacer_state(t, blocks)['size']
    recording = np.empty((FS * total, 2), dtype=np.float32)
    for second in range(total):
        t = second + np.arange(FS) / FS
        ripple = np.interp(t, coarse_t, size) - 0.5
        on = 1.0 if 1 <= second < total - 1 else 0.0
        left = 4e-4 * on * (1 + 0.3 * ripple) * np.sin(2 * np.pi * CARRIER * t + 0.4 + 0.3 * ripple)
        right = 3e-4 * on * (1 + 0.2 * ripple) * np.sin(2 * np.pi * CARRIER * t + 1.1 - 0.2 * ripple)
        recording[second * FS:(second + 1) * FS] = (np.stack([left, right], axis=1)
                                                    + 4e-6 * rng.standard_normal((FS, 2)))
    return recording


def analyse_session(recording, blocks, total):
    per_carrier, levels = {}, {}
    for carrier in CARRIERS:
        _times, _iq, ts, carrier_iq = extract_iq(recording, carrier)
        tone_on = (ts >= 3) & (ts < total - 3)
        per_carrier[carrier] = carrier_iq
        levels[carrier] = (20 * np.log10(np.maximum(np.median(abs(carrier_iq[tone_on]), axis=0), 1e-12))).tolist()
    chosen = max(CARRIERS, key=lambda carrier: max(levels[carrier]))      # strongest arrival, fixed rule
    smooth_iq, tone_db = per_carrier[chosen], levels[chosen]
    tone_ok = bool(max(tone_db) >= TONE_OK_DB)
    results = []
    for block in blocks:
        start, end = block['start_s'] + SKIP_S, block['end_s']
        use = (ts >= start) & (ts < end)
        summaries = {name: spectral_summary(trace) for name, trace in feature_traces(smooth_iq[use]).items()}
        consensus = lag_consensus_v2(summaries, end - start)
        rate = None if consensus['median_lag_s'] is None else 60 / consensus['median_lag_s']
        pace = block['breaths_per_minute']
        # Second rule, added 2026-12-12 before session 3 and shaped on sessions 1-2: at least two pitches,
        # each consistent on its own, must give the same rate within 10 %.
        pitch_rates = {}
        for carrier in CARRIERS:
            own = lag_consensus_v2({name: spectral_summary(trace) for name, trace in
                                    feature_traces(per_carrier[carrier][use]).items()}, end - start)
            pitch_rates[str(carrier)] = {'rate': None if own['median_lag_s'] is None else 60 / own['median_lag_s'],
                                         'consistent': bool(own['consistent'])}
        firm = sorted(v['rate'] for v in pitch_rates.values() if v['consistent'])
        agreeing = [(a, b) for i, a in enumerate(firm) for b in firm[i + 1:] if (b - a) <= 0.1 * (a + b) / 2]
        two_pitch_rate = float(np.mean(agreeing[0])) if agreeing else None
        results.append({**block, 'analysis_start_s': start, 'analysis_end_s': end,
                        'pitch_rates': pitch_rates, 'two_pitch_rate': two_pitch_rate,
                        'two_pitch_reading': bool(two_pitch_rate is not None and tone_ok),
                        'estimated_breaths_per_minute': rate,
                        'features_agreeing': consensus['features_within_10_percent_of_median'],
                        'reading_given': bool(consensus['consistent'] and tone_ok),
                        'error_breaths_per_minute': None if pace is None or rate is None else rate - pace,
                        'feature_lags_s': consensus['feature_lags_s']})
    return {'carriers_hz': CARRIERS, 'carrier_levels_db': {str(c): levels[c] for c in CARRIERS},
            'analysed_carrier_hz': chosen, 'tone_level_db': tone_db, 'tone_level_ok': tone_ok,
            'tone_ok_threshold_db': TONE_OK_DB, 'blocks': results}, ts, per_carrier


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--paces', default='15,10,7.5,free',
                        help='Breaths per minute per block, or "free". Usable range about 7 to 30.')
    parser.add_argument('--block-seconds', type=int, default=45)
    parser.add_argument('--label', default='', help='Who and where, e.g. "A, quiet office".')
    parser.add_argument('--volume', type=float, default=DEFAULT_VOLUME,
                        help='Speaker volume in percent while recording; the old volume is restored afterwards.')
    parser.add_argument('--count-free', action='store_true',
                        help='Ask the person to count their breaths during the free block.')
    parser.add_argument('--eyes', action='store_true',
                        help=f'Measure blinks with the webcam during a {EYE_SECONDS}-second free block at the end.')
    parser.add_argument('--kss', type=int, choices=range(1, 10), default=None,
                        help='With --eyes: self-rating 1 (extremely alert) to 9 (very sleepy). Asked on screen if not given.')
    parser.add_argument('--person', default='', help='Short name, to keep one person\'s sessions together.')
    parser.add_argument('--camera', type=int, default=0, help='Which webcam, if there are several.')
    parser.add_argument('--skip-check', action='store_true',
                        help='Skip the 6-second tone check that runs before the exercise.')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--no-window', action='store_true', help='Only with --dry-run.')
    parser.add_argument('--speed', type=float, default=1.0, help='Only with --dry-run: play the window faster.')
    parser.add_argument('--freeze', type=float, default=None,
                        help='Only with --dry-run: show the window at this session time for 6 s, then quit.')
    args = parser.parse_args()
    global COUNT_FREE, EYES
    COUNT_FREE, EYES = args.count_free, args.eyes
    if (args.no_window or args.speed != 1.0 or args.freeze is not None) and not args.dry_run:
        parser.error('--no-window, --speed and --freeze are only for --dry-run.')
    paces = [None if p.strip() == 'free' else float(p) for p in args.paces.split(',')]
    if args.eyes and paces[-1] is not None:
        parser.error('--eyes needs the session to end with a free block, e.g. --paces 15,10,7.5,free')
    blocks, total = make_schedule(paces, args.block_seconds, EYE_SECONDS if args.eyes else None)
    kss, eye_trace, tone_check = args.kss, None, None
    eye_span = (blocks[0]['start_s'], float(total))      # the camera runs beside the whole exercise

    if args.dry_run:
        print('DRY RUN: no sound, no microphone. Synthetic signal only.', flush=True)
        if args.freeze is not None:
            PacerWindow(pacer_state, INHALE_FRACTION, blocks, total).run(time.perf_counter(), freeze=args.freeze)
            return
        completed = True
        if not args.no_window:
            pacer = PacerWindow(pacer_state, INHALE_FRACTION, blocks, total)
            if args.eyes and kss is None:
                kss = pacer.ask_rating(KSS)
            completed = pacer.completed and pacer.run(time.perf_counter(), args.speed)
        recording, status, held = synthetic_session(blocks, total), 'dry-run', None
        if args.eyes:
            made_up_t, made_up = synthetic_minute('alert', eye_span[1] - eye_span[0])
            eye_trace = {'time_s': made_up_t + eye_span[0], 'ear_left': made_up, 'ear_right': made_up,
                         'error': ''}
    else:
        import sounddevice as sd
        devices, hosts = sd.query_devices(), sd.query_hostapis()

        def device(name, direction):
            matches = [i for i, d in enumerate(devices) if d['name'] == name
                       and hosts[d['hostapi']]['name'] == 'Windows WASAPI'
                       and d['max_' + direction + '_channels'] >= 2]
            if len(matches) != 1:
                raise RuntimeError('Built-in audio device is not uniquely available: ' + name)
            return matches[0]

        if not args.skip_check:
            print('Checking the tone first: 6 seconds. Sit where you will sit for the exercise.', flush=True)
            with speaker_volume.hold(args.volume):
                tone_check = preflight()
            if not tone_check['ok']:
                print('TONE CHECK FAILED. ' + tone_check['message'], flush=True)
                print('  Nothing was recorded. Fix it and run again, or add --skip-check to go ahead anyway.')
                return
            print(f"Tone check passed: {tone_check['best_db']:.0f} dB, "
                  f"{tone_check['best_db'] - TONE_OK_DB:.0f} dB above the minimum.", flush=True)
        pacer = PacerWindow(pacer_state, INHALE_FRACTION, blocks, total)   # drawn before any sound starts
        if args.eyes and kss is None:
            kss = pacer.ask_rating(KSS)                # asked before anything is measured
            if kss is None:
                print('Stopped early: nothing saved.')
                return
        print(f'SESSION STARTING: {total} seconds. Follow the circle on screen.', flush=True)
        camera, eye_file = None, None
        with speaker_volume.hold(args.volume) as held:
            try:
                recording = sd.playrec(build_tone(total), samplerate=FS, channels=2, dtype='float32',
                                       device=(device(MIC_NAME, 'input'), device(SPEAKER_NAME, 'output')),
                                       latency='high', blocking=False)
                t0, clock0 = time.perf_counter(), time.time()
                if args.eyes:
                    # A separate program, so the camera work cannot disturb the sound or the animation.
                    # It records from the first block to the end of the session, beside the breathing.
                    handle, eye_file = tempfile.mkstemp(suffix='.npz')
                    os.close(handle)
                    camera = subprocess.Popen(
                        [sys.executable, str(Path(__file__).with_name('eye_minute.py')), '--child',
                         '--record-from', repr(clock0 + eye_span[0]), '--seconds', str(eye_span[1] - eye_span[0]),
                         '--camera', str(args.camera), '--out', eye_file],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW)
                completed = pacer.run(t0)
                if completed:
                    sd.wait()
                status = str(sd.get_status())
            finally:
                sd.stop()
                if camera is not None:
                    try:
                        camera.wait(timeout=20 if completed else 0.1)
                    except subprocess.TimeoutExpired:
                        camera.kill()                  # this also switches the camera off
                        camera.wait()
        print('SESSION FINISHED. Sound stopped' + (', camera off.' if args.eyes else '.'), flush=True)
        if eye_file is not None:
            try:
                if completed:
                    with np.load(eye_file) as saved:
                        eye_trace = {'time_s': saved['clock_s'] - clock0, 'ear_left': saved['ear_left'],
                                     'ear_right': saved['ear_right'], 'error': str(saved['error'])}
            except (OSError, ValueError, KeyError) as problem:
                eye_trace = {'time_s': np.array([]), 'ear_left': np.array([]), 'ear_right': np.array([]),
                             'error': f'the camera program gave no data ({problem})'}
            finally:
                os.unlink(eye_file)
    if not completed:
        print('Stopped early: nothing saved.')
        return

    analysis, ts, per_carrier = analyse_session(recording, blocks, total)
    report = {'utc': datetime.now(timezone.utc).isoformat(), 'kind': 'guided_breathing', 'label': args.label,
              'person': args.person,
              'duration_s': total, 'output_peak_dbfs_per_carrier': float(20 * np.log10(LEVEL)),
              'speaker_volume': held,
              'audio_status': status, 'feature_rate_hz': 20, 'inhale_fraction': INHALE_FRACTION,
              'tone_check_before': tone_check, **analysis,
              'notes': ['Labels are the pace shown on screen, not a measurement of the breathing.',
                        'Pacer and audio clocks can differ by a few tenths of a second.',
                        'Paced breathing is more regular than natural breathing; the free block has no label.',
                        'No raw microphone audio is saved.']}
    for block in analysis['blocks']:
        pace = 'free' if block['breaths_per_minute'] is None else f"{block['breaths_per_minute']:g}/min"
        rate = block['estimated_breaths_per_minute']
        print(f"  shown {pace:>8}   estimated {'-' if rate is None else format(rate, '.1f'):>5}/min   "
              f"{block['features_agreeing']}/5 agree   {'READING' if block['reading_given'] else 'no reading':10}   |   two-pitch rule: "
              + (f"{block['two_pitch_rate']:.1f}/min" if block['two_pitch_reading'] else 'no reading'))
    for carrier in CARRIERS:
        left, right = analysis['carrier_levels_db'][str(carrier)]
        print(f'  pitch {carrier / 1000:g} kHz arrives at {left:.1f} / {right:.1f} dB'
              + ('   <- analysed' if carrier == analysis['analysed_carrier_hz'] else ''))
    print(f"  tone level {analysis['tone_level_db'][0]:.1f} / {analysis['tone_level_db'][1]:.1f} dB "
          f"({'ok' if analysis['tone_level_ok'] else 'TOO WEAK: no readings given'})")
    if args.eyes:
        if eye_trace['error'] or not len(eye_trace['time_s']):
            eyes = {'reading_given': False, 'problems': [eye_trace['error'] or 'the camera gave no pictures']}
        else:
            eyes = analyse_eyes(eye_trace['time_s'], (eye_trace['ear_left'] + eye_trace['ear_right']) / 2)
        last = analysis['blocks'][-1]
        natural = last['estimated_breaths_per_minute'] if last['reading_given'] else None
        check = breathing_check(natural, earlier_free_rates(args.person), eyes.get('energy_value'))
        per_block = ([] if not len(eye_trace['time_s'])
                     else blinks_per_block(eyes, float(eye_trace['time_s'][0]), blocks))
        report.update(self_rating_kss=kss, eyes=eyes, breathing_check=check,
                      eye_recording={'start_s': eye_span[0], 'end_s': eye_span[1], 'blocks': per_block})
        report['notes'].append('No picture or video is saved: only two eye-openness numbers per frame.')
        report['notes'].append('The fatigued-to-energised value uses anchors from published studies on other '
                               'equipment; it has not been validated here.')
        report['notes'].append('Blinks were recorded through the whole exercise. Following the circle is not '
                               'natural behaviour, so the free block is the one to compare between sessions.')
        print('EYES, recorded beside the whole exercise:')
        print('\n'.join(describe(eyes)))
        for row in per_block:
            pace = 'free' if row['breaths_per_minute'] is None else f"{row['breaths_per_minute']:g}/min"
            mean = row['mean_blink_duration_ms']
            print(f"    during {pace:>8}: {row['blink_count']:2d} blinks "
                  f"({row['blinks_per_minute']:.0f}/min), mean "
                  + ('-' if mean is None else f'{mean:.0f} ms'))
        usual = check['usual_breaths_per_minute']
        print('  breathing: ' + ('no reading' if natural is None else f'{natural:.1f}/min')
              + ('' if usual is None else f", usual {usual:.1f}/min ({check['difference']:+.1f})")
              + f"   ->  {check['verdict']}")
        print('  self-rating: ' + ('not asked' if kss is None else f'{kss} ({KSS[kss]})'))
    if args.dry_run:
        return
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = 'guided-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    (OUT_DIR / (stem + '.json')).write_text(json.dumps(report, indent=2), encoding='utf-8')
    eye_arrays = {} if eye_trace is None else {'eye_' + name: eye_trace[name]
                                               for name in ('time_s', 'ear_left', 'ear_right')}
    np.savez_compressed(OUT_DIR / (stem + '-features.npz'), time_s=ts, **eye_arrays,
                        **{f'iq_{carrier}': per_carrier[carrier] for carrier in CARRIERS})
    print('REPORT:', OUT_DIR / (stem + '.json'))


if __name__ == '__main__':
    main()
