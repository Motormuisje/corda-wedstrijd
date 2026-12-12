"""Blink and eye-closure measures from one minute of eyelid numbers, and the fatigued-to-energised value.

Input is one number per camera frame: how open the eyes are (the "eye aspect ratio", Soukupova & Cech
2016). No picture ever reaches this file.

Every rule and anchor below was fixed on 2026-12-12 from published work, BEFORE any eye recording
existed in this project. They are provisional: nothing here has been checked on this webcam or person.

Sources
  [1] Caffier, Erdmann & Ullsperger (2003). Experimental evaluation of eye-blink parameters as a
      drowsiness measure. Eur J Appl Physiol 89(3-4):319-325. doi:10.1007/s00421-003-0807-5.
      60 adults, infrared lid sensor. Blink duration and reopening time rise reliably with drowsiness.
      Mean blink duration about 202 ms alert and 259 ms drowsy (figures taken from secondary sources
      that quote the paper; the full text was not available to check them).
  [2] Schleicher, Galley, Briest & Galley (2008). Blinks and saccades as indicators of fatigue in
      sleepiness warnings: looking tired? Ergonomics 51(7):982-1010. doi:10.1080/00140130701817062.
      129 participants. Blink duration, delay of lid reopening, blink interval and lid closure speed
      were the best indicators.
  [3] Ingre, Akerstedt, Peters, Anund & Kecklund (2006). Subjective sleepiness, simulated driving
      performance and blink duration: examining individual differences. J Sleep Res 15(1):47-53.
      doi:10.1111/j.1365-2869.2006.00504.x. Blink duration rises with the Karolinska Sleepiness Scale,
      with large differences between people.
  [4] Abe (2023). PERCLOS-based technologies for detecting drowsiness: current evidence and future
      directions. Sleep Advances 4(1):zpad006. doi:10.1093/sleepadvances/zpad006. PERCLOS = share of
      time the eyes are more than 80 % closed; definitions vary; weak for mild and moderate drowsiness.
  [5] Wierwille et al. (1994), NHTSA final report (origin of PERCLOS) and Dinges et al. (1998), NHTSA
      report (validation against vigilance lapses), both as cited in [4].
  [6] Ayoob, Grace & Steinfeld (2005), Carnegie Mellon: a commercial PERCLOS monitor used 8 % over
      1 minute as its most sensitive warning threshold (10 % over 2 min, 12 % over 3 min).
  [7] Soukupova & Cech (2016). Real-time eye blink detection using facial landmarks. 21st Computer
      Vision Winter Workshop. The eye aspect ratio.
  [8] Ebrahimian Hadi Kiashari, Nahvi, Homayounfard & Bakhoda (2019). Monitoring the variation in
      driver respiration rate from wakefulness to drowsiness. J Sleep Sci 3(1-2):1-9. 12 drivers:
      breathing slowed by 3.5 per minute from wakefulness to extreme drowsiness; its spread rose 0.7.
  [9] Guede-Fernandez, Fernandez-Chimeno, Ramos-Castro & Garcia-Gonzalez (2019). Driver drowsiness
      detection based on respiratory signal analysis. IEEE Access 7:81826-81838.
      doi:10.1109/ACCESS.2019.2924481. Uses breath-to-breath variability over minutes of driving.
  [10] Akerstedt & Gillberg (1990). Subjective and objective sleepiness in the active individual.
      Int J Neurosci 52(1-2):29-37. The Karolinska Sleepiness Scale (1-9), used as the self-rating.
"""
from datetime import datetime
import numpy as np

# --- fixed 2026-12-12, before the first eye recording ---------------------------------------------
MIN_SECONDS, MIN_FPS, MIN_FACE_FRACTION = 50.0, 20.0, 0.80     # below any of these: no reading
EDGE_OPENNESS, HALF_OPENNESS, DEEP_OPENNESS = 0.8, 0.5, 0.3     # 20 % closed, half closed, a real blink
PERCLOS_OPENNESS = 0.2                                          # "more than 80 % closed" [4]
LONG_CLOSURE_S = 0.5                                            # longer than a blink [4]
MIN_BLINKS = 5                                                  # for a mean blink duration
ALERT_BLINK_MS, DROWSY_BLINK_MS = 202.0, 259.0                  # [1]
PERCLOS_DROWSY = 0.08                                           # [6], one-minute window
BREATH_DROWSY_DROP = 3.5                                        # breaths per minute [8]
MIN_BASELINE_SESSIONS = 3

KSS = {1: 'Extremely alert', 2: 'Very alert', 3: 'Alert', 4: 'Rather alert', 5: 'Neither alert nor sleepy',
       6: 'Some signs of sleepiness', 7: 'Sleepy, no effort to stay awake',
       8: 'Sleepy, some effort to stay awake', 9: 'Very sleepy, fighting sleep'}


def eye_aspect_ratio(p):
    """p: six (x, y) points around one eye: corner, two upper lid, corner, two lower lid [7]."""
    p = np.asarray(p, dtype=float)
    width = np.linalg.norm(p[0] - p[3])
    return float((np.linalg.norm(p[1] - p[5]) + np.linalg.norm(p[2] - p[4])) / (2 * max(width, 1e-9)))


def _crossing(t, o, i_out, i_in, level):
    """Time at which openness passes `level` between an outside sample and an inside sample."""
    span = o[i_out] - o[i_in]
    return t[i_out] + (t[i_in] - t[i_out]) * ((o[i_out] - level) / span if span > 0 else 0.5)


def analyse_eyes(t, ear):
    """t: seconds per frame. ear: eye aspect ratio per frame, NaN where no face was found."""
    t, ear = np.asarray(t, dtype=float), np.asarray(ear, dtype=float)
    seen = np.isfinite(ear)
    seconds = float(t[-1] - t[0]) if len(t) > 1 else 0.0
    frame_s = float(np.median(np.diff(t))) if len(t) > 1 else float('nan')
    fps = 1 / frame_s if frame_s and frame_s > 0 else 0.0
    face_fraction = float(seen.mean()) if len(t) else 0.0
    result = {'seconds': seconds, 'frames': int(len(t)), 'frames_per_second': fps, 'face_found_fraction': face_fraction,
              'reading_given': False, 'problems': []}
    if seconds < MIN_SECONDS:
        result['problems'].append(f'only {seconds:.0f} s recorded (need {MIN_SECONDS:.0f})')
    if fps < MIN_FPS:
        result['problems'].append(f'camera too slow: {fps:.0f} frames per second (need {MIN_FPS:.0f}); more light helps')
    if face_fraction < MIN_FACE_FRACTION:
        result['problems'].append(f'face found in only {100 * face_fraction:.0f} % of frames (need '
                                  f'{100 * MIN_FACE_FRACTION:.0f} %)')
    if result['problems']:
        return result

    values = ear[seen]
    high, low = np.percentile(values, 90), np.percentile(values, 0.5)
    open_level = float(np.median(values[values > (high + low) / 2]))        # the usual open eye
    closure_seen = bool((open_level - low) / open_level >= 0.35)
    closed_level = float(low) if closure_seen else 0.35 * open_level        # no full closure seen: assume
    o = np.where(seen, (ear - closed_level) / (open_level - closed_level), np.nan)

    n, blinks, long_closures, interrupted = len(o), [], [], 0
    in_blink = np.zeros(n, dtype=bool)
    below = seen & (np.nan_to_num(o, nan=1.0) < HALF_OPENNESS)
    i = 0
    while i < n:
        if not below[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and below[j + 1]:
            j += 1
        first, last = i, j
        i = j + 1
        if np.min(o[first:last + 1]) > DEEP_OPENNESS:
            continue                                                         # a shallow dip, not a blink
        a, b = first, last
        while a - 1 >= 0 and seen[a - 1] and o[a - 1] < EDGE_OPENNESS:
            a -= 1
        while b + 1 < n and seen[b + 1] and o[b + 1] < EDGE_OPENNESS:
            b += 1
        if a == 0 or b == n - 1 or not seen[a - 1] or not seen[b + 1]:
            interrupted += 1                                                 # cut by the edge or a lost face
            continue
        edge = (_crossing(t, o, a - 1, a, EDGE_OPENNESS), _crossing(t, o, b + 1, b, EDGE_OPENNESS))
        half = (_crossing(t, o, first - 1, first, HALF_OPENNESS), _crossing(t, o, last + 1, last, HALF_OPENNESS))
        # Start of closing to end of reopening [1], by extending both flanks in a straight line to fully open.
        stretch = (1 - EDGE_OPENNESS) / (EDGE_OPENNESS - HALF_OPENNESS)
        full = (edge[1] - edge[0]) + stretch * ((half[0] - edge[0]) + (edge[1] - half[1]))
        event = {'at_s': float(half[0] - t[0]), 'duration_ms': float(1000 * full),
                 'half_closed_ms': float(1000 * (half[1] - half[0])),
                 'reopening_ms': float(1000 * (edge[1] - t[first + int(np.argmin(o[first:last + 1]))]))}
        if full >= LONG_CLOSURE_S:
            long_closures.append(event)
        else:
            blinks.append(event)
            in_blink[a:b + 1] = True

    shut = seen & (np.nan_to_num(o, nan=1.0) < PERCLOS_OPENNESS)
    perclos_all = float(shut.sum() / seen.sum())
    perclos_slow = float((shut & ~in_blink).sum() / seen.sum())             # quick blinks left out [4]
    minutes = seconds * face_fraction / 60
    durations = [e['duration_ms'] for e in blinks]
    mean_ms = float(np.mean(durations)) if len(durations) >= MIN_BLINKS else None

    def score(x, best, worst):
        return float(100 * np.clip((worst - x) / (worst - best), 0, 1))

    blink_score = None if mean_ms is None else score(mean_ms, ALERT_BLINK_MS, DROWSY_BLINK_MS)
    closure_score = score(perclos_slow, 0.0, PERCLOS_DROWSY)
    # The more tired of the two signs counts. Eye closure alone cannot show "energised": PERCLOS is
    # known to miss mild and moderate drowsiness [4], so without enough blinks there is no reading
    # unless the closure sign is itself clearly low.
    if blink_score is not None:
        value = min(blink_score, closure_score)
    elif closure_score <= 50:
        value = closure_score
    else:
        value = None
        result['problems'].append(f'only {len(durations)} complete blinks (need {MIN_BLINKS})')
    result.update({
        'open_level': open_level, 'closed_level': closed_level, 'full_closure_seen': closure_seen,
        'blink_count': len(blinks), 'long_closure_count': len(long_closures), 'interrupted_events': interrupted,
        'blinks_per_minute': float((len(blinks) + len(long_closures)) / minutes),
        'mean_blink_duration_ms': mean_ms,
        'mean_half_closed_ms': float(np.mean([e['half_closed_ms'] for e in blinks])) if blinks else None,
        'mean_reopening_ms': float(np.mean([e['reopening_ms'] for e in blinks])) if blinks else None,
        'perclos_all': perclos_all, 'perclos_without_blinks': perclos_slow,
        'blink_duration_score': blink_score, 'eye_closure_score': closure_score,
        'energy_value': value, 'energy_band': band(value), 'reading_given': value is not None,
        'blinks': blinks, 'long_closures': long_closures,
        'anchors': {'blink_ms_alert': ALERT_BLINK_MS, 'blink_ms_drowsy': DROWSY_BLINK_MS,
                    'perclos_drowsy': PERCLOS_DROWSY, 'fixed': '2026-12-12, before the first eye recording'},
        'notes': ['0 = fatigued, 100 = energised. Anchors come from other equipment and other people; provisional.',
                  'Blink timing is limited by the camera: one frame is about %.0f ms.' % (1000 * frame_s),
                  'Blink rate is reported but not scored: it depends strongly on the task.']})
    return result


def band(value):
    if value is None:
        return 'no reading'
    return 'energised' if value >= 67 else 'in between' if value >= 34 else 'fatigued'


def breathing_check(rate, earlier_rates, energy_value):
    """Does natural breathing point the same way as the eyes? Compared with the person's own usual rate,
    because there is no published rate that separates tired from alert across people [8][9]."""
    out = {'natural_breaths_per_minute': rate, 'earlier_sessions': len(earlier_rates), 'usual_breaths_per_minute': None,
           'difference': None, 'drowsy_drop_reference': BREATH_DROWSY_DROP, 'slowed': None, 'verdict': None}
    if rate is None:
        out['verdict'] = 'no breathing reading in this minute'
    elif len(earlier_rates) < MIN_BASELINE_SESSIONS:
        out['verdict'] = (f'no personal baseline yet ({len(earlier_rates)} of {MIN_BASELINE_SESSIONS} '
                          'earlier natural-breathing readings)')
    else:
        usual = float(np.median(earlier_rates))
        slowed = bool(rate - usual <= -BREATH_DROWSY_DROP / 2)
        out.update(usual_breaths_per_minute=usual, difference=float(rate - usual), slowed=slowed)
        if energy_value is None:
            out['verdict'] = 'breathing slower than usual' if slowed else 'breathing not slower than usual'
        else:
            out['verdict'] = ('points the same way as the eyes' if slowed == (energy_value < 50)
                              else 'points the other way from the eyes')
    return out


# --- comparing two measurements of one person, fixed 2026-12-12 before any pair existed -----------
# How big a change has to be before it counts as a move. Each is a fraction of a published
# alert-to-drowsy difference. The fractions are a judgement call, not a published figure.
MOVE_BLINK_MS = (DROWSY_BLINK_MS - ALERT_BLINK_MS) / 3      # 19 ms, a third of the 57 ms gap [1]
MOVE_PERCLOS = 100 * PERCLOS_DROWSY / 3                     # 2.7 %, a third of the warning level [6]
                                                            # in percent: record_of stores it that way
MOVE_BREATHING = BREATH_DROWSY_DROP / 2                     # 1.75 per minute, half the published drop [8]
SIGNS = (('mean_blink_duration_ms', 'blink duration', MOVE_BLINK_MS, 'ms', 1, '{:+.0f}'),
         ('perclos_without_blinks', 'eyes closed', MOVE_PERCLOS, '% of the time', 1, '{:+.1f}'),
         ('natural_breaths_per_minute', 'breathing rate', MOVE_BREATHING, 'per minute', -1, '{:+.1f}'))


def record_of(report):
    """The few numbers a comparison needs, out of a saved session report."""
    eyes = report.get('eyes') or {}
    breathing = (report.get('breathing_check') or {}).get('natural_breaths_per_minute')
    return {'utc': report.get('utc'), 'person': report.get('person') or '',
            'kss': report.get('self_rating_kss'), 'energy_value': eyes.get('energy_value'),
            'mean_blink_duration_ms': eyes.get('mean_blink_duration_ms'),
            'perclos_without_blinks': None if eyes.get('perclos_without_blinks') is None
            else 100 * eyes['perclos_without_blinks'],
            'natural_breaths_per_minute': breathing, 'blinks_per_minute': eyes.get('blinks_per_minute')}


def compare(earlier, later):
    """Is this person more tired than they were earlier, less tired, or too close to call?

    Each sign votes on its own, and they have to agree. A sign votes "more tired" when it has moved
    by at least the amount above in the direction the published work reports for growing drowsiness:
    blinks longer [1][2][3], eyes closed more of the time [4], breathing slower [8].
    """
    minutes = None
    if earlier.get('utc') and later.get('utc'):
        minutes = (datetime.fromisoformat(later['utc']) - datetime.fromisoformat(earlier['utc'])).total_seconds() / 60
    out = {'minutes_apart': minutes, 'signs': [], 'votes': {'more tired': 0, 'less tired': 0, 'no move': 0},
           'verdict': None, 'comparable': True}
    for key, name, move, unit, direction, pattern in SIGNS:
        before, after = earlier.get(key), later.get(key)
        if before is None or after is None:
            out['signs'].append({'name': name, 'change': None, 'unit': unit, 'vote': 'not measured both times',
                                 'before': before, 'after': after, 'counts_as_a_move': move})
            continue
        change = after - before
        vote = ('more tired' if change * direction >= move else 'less tired' if change * direction <= -move
                else 'no move')
        out['votes'][vote] += 1
        out['signs'].append({'name': name, 'change': change, 'shown': pattern.format(change), 'unit': unit,
                             'vote': vote, 'before': before, 'after': after, 'counts_as_a_move': move})
    measured = out['votes']['more tired'] + out['votes']['less tired'] + out['votes']['no move']
    if not measured:
        out.update(verdict='nothing could be compared', comparable=False)
    elif out['votes']['more tired'] and out['votes']['less tired']:
        out['verdict'] = 'the signs disagree'
    elif out['votes']['more tired']:
        out['verdict'] = 'more tired'
    elif out['votes']['less tired']:
        out['verdict'] = 'less tired'
    else:
        out['verdict'] = 'too close to call'
    for field in ('kss', 'energy_value'):
        before, after = earlier.get(field), later.get(field)
        out[field + '_change'] = None if before is None or after is None else after - before
    out['caution'] = ('Nothing here is validated. Two measurements of one person on one day cannot show '
                      'that the method works; they show what it reports.')
    return out


def describe_comparison(result, earlier, later):
    apart = result['minutes_apart']
    lines = ['  ' + ('two measurements' if apart is None else f'{apart:.0f} minutes apart')
             + f"   ->  {result['verdict'].upper()}"]
    for sign in result['signs']:
        if sign['change'] is None:
            lines.append(f"  {sign['name']:<16} {'-':>8}   {sign['vote']}")
        else:
            lines.append(f"  {sign['name']:<16} {sign['shown']:>8} {sign['unit']:<14} "
                         f"({sign['before']:.1f} -> {sign['after']:.1f}, a move needs "
                         f"{sign['counts_as_a_move']:.1f})   {sign['vote']}")
    if result.get('kss_change') is not None:
        lines.append(f"  self-rating      {result['kss_change']:+d}          "
                     f"({earlier['kss']} -> {later['kss']}, higher means sleepier)")
    if result.get('energy_value_change') is not None:
        lines.append(f"  energy value     {result['energy_value_change']:+.0f}          "
                     f"({earlier['energy_value']:.0f} -> {later['energy_value']:.0f}, 0 fatigued ... 100 energised)")
    lines.append('  ' + result['caution'])
    return lines


def synthetic_minute(state='alert', seconds=60.0, fps=30.0, seed=3):
    """Made-up eyelid trace for testing: 'alert' (short blinks) or 'tired' (long blinks, two slow closures)."""
    rng = np.random.default_rng(seed)
    t = np.cumsum(np.full(int(seconds * fps), 1 / fps) + rng.normal(0, 0.0015, int(seconds * fps)))
    opened, closed = 0.30, 0.09
    openness = np.ones(len(t))
    per_minute, close_s, open_s = (16, 0.063, 0.138) if state == 'alert' else (20, 0.085, 0.185)
    count = max(2, round(per_minute * seconds / 60))
    gap = (seconds - 5) / count                                              # spread out, so blinks never overlap
    starts = [s for s in 2 + gap * (np.arange(count) + rng.uniform(0.1, 0.6, count))
              if state == 'alert' or min(abs(s - 15.5), abs(s - 41.5)) > 2.5]
    events = [(s, close_s, 0.0, open_s) for s in starts]
    if state == 'tired':
        events += [(15.0, 0.25, 1.6, 0.4), (41.0, 0.25, 2.2, 0.4)]
    for start, closing, hold, reopening in events:
        x = t - start
        shape = np.where(x < closing, 1 - x / closing,
                         np.where(x < closing + hold, 0.0, (x - closing - hold) / reopening))
        openness = np.where((x >= 0) & (x < closing + hold + reopening), np.minimum(openness, shape), openness)
    ear = closed + (opened - closed) * openness + rng.normal(0, 0.006, len(t))
    return t, ear


def describe(result):
    """Plain-text lines for the terminal."""
    if not result['reading_given'] and 'blink_count' not in result:
        return ['  eyes: NO READING: ' + '; '.join(result['problems'])]
    mean = result['mean_blink_duration_ms']
    lines = [f"  camera: {result['frames_per_second']:.0f} frames per second, face found in "
             f"{100 * result['face_found_fraction']:.0f} % of frames",
             f"  blinks: {result['blink_count']} ({result['blinks_per_minute']:.0f} per minute), mean duration "
             + ('-' if mean is None else f'{mean:.0f} ms')
             + f"   [published: about {ALERT_BLINK_MS:.0f} ms alert, {DROWSY_BLINK_MS:.0f} ms drowsy]",
             f"  eyes closed: {100 * result['perclos_without_blinks']:.1f} % of the time outside blinks, "
             f"{result['long_closure_count']} closures over {LONG_CLOSURE_S} s"
             f"   [published warning level: {100 * PERCLOS_DROWSY:.0f} %]"]
    if result['reading_given']:
        lines.append(f"  FATIGUED 0 ... 100 ENERGISED:  {result['energy_value']:.0f}  ({result['energy_band']})"
                     '   provisional, not validated')
    else:
        lines.append('  eyes: NO READING: ' + '; '.join(result['problems']))
    return lines


if __name__ == '__main__':
    for state in ('alert', 'tired'):
        print(state.upper(), '(made-up signal)')
        print('\n'.join(describe(analyse_eyes(*synthetic_minute(state)))))
