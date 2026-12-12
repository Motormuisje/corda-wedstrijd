"""How energetic a person is likely to be at each hour of the day, and how their own data bends it.

There is no way to predict one person's day from the handful of recordings this project has. So the
curve starts as a published pattern that holds for people in general, and bends towards the person's
own measurements as those accumulate. On day one it is entirely the published pattern, and it says so.

The shape (from [13][14][15])

  - **Sleep pressure** builds from the moment of waking and never lets up during the day. In the
    two-process model this is process S, rising towards a ceiling [13][14].
  - **The body clock** runs against it, strongest in the middle of the day. This is process C [13].
  - **The early-afternoon dip is real and is not about lunch.** It shows up in people who ate
    nothing and who do not know the time. It is thought to follow the 12-hour harmonic of the body
    clock, and a heavy lunch makes it worse rather than causing it [15].
  - **Sleep inertia** makes the first hour after waking worse than the hour that follows it.

**The numbers below are tuned to produce the pattern those papers describe. They are not fitted to
any published parameter set, and they were never fitted to a person.** Treat the curve as a sensible
default shape, not as a measurement.

Sources (numbering continues from FINDINGS.md)

  [13] Borbély (1982). A two process model of sleep regulation. *Human Neurobiology* 1(3):195-204.
       Process S rises during waking and falls during sleep; process C is the circadian part.
  [14] Daan, Beersma & Borbély (1984). Timing of human sleep: recovery process gated by a circadian
       pacemaker. *American Journal of Physiology* 246(2):R161-78. The waking time constant of about
       18 hours used below comes from this line of work; it was not checked against the paper.
  [15] Monk (2005). The post-lunch dip in performance. *Clinics in Sports Medicine* 24(2):e15-23.
       The dip "can occur even when the individual has had no lunch and is unaware of the time of
       day", and "may be linked to the size of the 12-hour harmonic in the circadian system".
  [16] Horne & Östberg (1976). A self-assessment questionnaire to determine morningness-eveningness
       in human circadian rhythms. *International Journal of Chronobiology* 4(2):97-110. The
       morning/evening type idea behind the chronotype shift. Cited from memory, not looked up.
"""
import math
from datetime import datetime

# --- the published shape, fixed 2026-12-12 before any day was predicted --------------------------
BASE = 80.0                 # a well-rested person's level before the day wears on them
CLOCK_SWING = 8.0           # how much the body clock lifts and lowers the day
CLOCK_PEAK_H = 14.0         # when the body clock's own contribution is strongest
PRESSURE_SWING = 32.0       # how much a full waking day costs
PRESSURE_TAU_H = 18.2       # process S time constant [14]
DIP_DEPTH = 13.0            # the early-afternoon dip [15]
DIP_AT_H = 14.5             # when it bottoms out
DIP_WIDTH_H = 1.2
INERTIA_DEPTH = 18.0        # sleep inertia just after waking
INERTIA_TAU_H = 0.6
CHRONOTYPE_SHIFT_H = {'morning': -1.5, 'intermediate': 0.0, 'evening': 1.5}
# How fast the person's own measurements take over. With this many measurements' worth of weight
# nearby, the curve is half theirs and half the published shape.
PERSONAL_HALFWAY = 4.0
NEARBY_HOURS = 2.0          # a measurement counts towards hours this far away, less and less


def hours(text):
    """'07:30' -> 7.5"""
    parts = str(text).split(':')
    try:
        if len(parts) != 2:
            raise ValueError
        h, m = int(parts[0]), int(parts[1])
        if not (0 <= h <= 24 and 0 <= m < 60):
            raise ValueError
    except ValueError:
        raise ValueError(f'"{text}" is not a time. Write it as HH:MM, for example 14:30.') from None
    return h + m / 60


def clock(value):
    """7.5 -> '07:30'"""
    value %= 24
    return f'{int(value):02d}:{int(round((value % 1) * 60)) % 60:02d}'


def published(at_h, wake_h=7.0, chronotype='intermediate'):
    """The day-curve for people in general: 0 fatigued ... 100 energised."""
    shift = CHRONOTYPE_SHIFT_H.get(chronotype, 0.0)
    awake = max(0.0, at_h - wake_h)
    body_clock = CLOCK_SWING * math.cos(2 * math.pi * (at_h - CLOCK_PEAK_H - shift) / 24)
    pressure = PRESSURE_SWING * (1 - math.exp(-awake / PRESSURE_TAU_H))
    dip = DIP_DEPTH * math.exp(-((at_h - DIP_AT_H - shift) ** 2) / (2 * DIP_WIDTH_H ** 2))
    inertia = INERTIA_DEPTH * math.exp(-awake / INERTIA_TAU_H)
    return max(0.0, min(100.0, BASE + body_clock - pressure - dip - inertia))


def personal_adjustment(at_h, measurements, wake_h=7.0, chronotype='intermediate'):
    """How far this person sits from the published shape at this hour, held back while data is thin.

    Each measurement is (hour of day, measured energy value). A measurement counts for less the
    further its hour is from the hour being predicted, and the whole adjustment is shrunk towards
    zero until there is enough of it, so three sessions cannot redraw the day.
    """
    weight_total, residual_total = 0.0, 0.0
    for when_h, value in measurements:
        gap = abs(((when_h - at_h + 12) % 24) - 12)
        weight = math.exp(-(gap ** 2) / (2 * NEARBY_HOURS ** 2))
        if weight < 0.05:
            continue
        weight_total += weight
        residual_total += weight * (value - published(when_h, wake_h, chronotype))
    if not weight_total:
        return 0.0, 0.0
    share = weight_total / (weight_total + PERSONAL_HALFWAY)
    return share * (residual_total / weight_total), share


def predict(at_h, measurements=(), wake_h=7.0, chronotype='intermediate'):
    """The curve this person gets: the published shape, bent towards their own measurements."""
    base = published(at_h, wake_h, chronotype)
    adjustment, share = personal_adjustment(at_h, measurements, wake_h, chronotype)
    return {'at_h': at_h, 'clock': clock(at_h), 'published': base,
            'value': max(0.0, min(100.0, base + adjustment)),
            'personal_adjustment': adjustment, 'personal_share': share}


def measurements_from(records):
    """(hour of day, energy value) from saved measurements that produced a value."""
    out = []
    for record in records:
        if record.get('energy_value') is None or not record.get('utc'):
            continue
        local = datetime.fromisoformat(record['utc']).astimezone()
        out.append((local.hour + local.minute / 60, float(record['energy_value'])))
    return out


PEAK_HOURS, DIP_HOURS = 2.0, 1.5
PERSONAL_ENOUGH = 0.25      # below this, a peak or dip is the published shape and not this person's


def local_profile(measurements=(), wake_h=7.0, chronotype='intermediate',
                  day_start_h=8.0, day_end_h=18.0, break_minutes=15):
    """When this person's best and worst stretches fall, worked out on this laptop.

    Same shape as the profile the dashboard expects, so it can stand in for the one a cloud service
    would hold. `known` lists only what this person's own measurements back up: everything else is
    the published default, and anything built on this must not claim it as a personal pattern.
    """
    step = 0.25
    rows, at = [], day_start_h
    while at < day_end_h - 1e-9:
        rows.append(predict(at, measurements, wake_h, chronotype))
        at += step
    # wake_h and chronotype travel with the profile so anything downstream can redraw the same curve.
    profile = {'break_minutes': int(break_minutes), 'known': [],
               'wake_h': wake_h, 'chronotype': chronotype}
    if not rows:
        return profile

    def window(span, best):
        count = max(1, int(round(span / step)))
        if count > len(rows):
            count = len(rows)
        pick = (max if best else min)(range(len(rows) - count + 1),
                                      key=lambda i: sum(r['value'] for r in rows[i:i + count]) / count)
        chunk = rows[pick:pick + count]
        share = sum(r['personal_share'] for r in chunk) / count
        return clock(chunk[0]['at_h']), clock(chunk[-1]['at_h'] + step), share

    peak_start, peak_end, peak_share = window(PEAK_HOURS, True)
    dip_start, dip_end, dip_share = window(DIP_HOURS, False)
    profile.update(peak_start=peak_start, peak_end=peak_end, dip_start=dip_start, dip_end=dip_end)
    if peak_share >= PERSONAL_ENOUGH:
        profile['known'] += ['peak_end', 'peak_start']
    if dip_share >= PERSONAL_ENOUGH:
        profile['known'] += ['dip_end', 'dip_start']
    profile['known'] = sorted(profile['known'])
    profile['personal_share'] = {'peak': peak_share, 'dip': dip_share}
    return profile


def bar(value, width=10):
    filled = int(round(width * max(0.0, min(100.0, value)) / 100))
    return '#' * filled + '.' * (width - filled)


def day_rows(start_h, end_h, step_h=0.5, **kwargs):
    at = start_h
    while at < end_h - 1e-9:
        yield predict(at, **kwargs)
        at += step_h


def describe_day(start_h=7.0, end_h=23.0, **kwargs):
    lines = []
    for row in day_rows(start_h, end_h, 1.0, **kwargs):
        note = ''
        if row['personal_share'] > 0.01:
            note = f"   ({row['personal_share'] * 100:.0f} % from your own measurements)"
        lines.append(f"  {row['clock']}  {bar(row['value'])}  {row['value']:5.1f}{note}")
    return lines


if __name__ == '__main__':
    for chronotype in ('morning', 'intermediate', 'evening'):
        print(f'{chronotype.upper()} type, awake at 07:00, no personal data')
        print('\n'.join(describe_day(7.0, 23.0, wake_h=7.0, chronotype=chronotype)))
        print()
