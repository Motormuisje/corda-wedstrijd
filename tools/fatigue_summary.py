"""Every session with an eye minute, in one table: the self-rating next to what was measured.

This is how the fatigued-to-energised value gets checked. The self-rating (Karolinska Sleepiness
Scale, 1 extremely alert ... 9 very sleepy) is the reference; the eye value and the breathing rate
are the things being tested against it. A handful of sessions proves nothing either way.

  fatigue_summary.py
"""
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'experiments'


def rows():
    for path in sorted(list((ROOT / 'guided').glob('guided-*.json')) + list((ROOT / 'eyes').glob('eyes-*.json')),
                       key=lambda p: p.name.split('-', 1)[1]):
        data = json.loads(path.read_text(encoding='utf-8'))
        eyes = data.get('eyes')
        if not eyes:
            continue
        check = data.get('breathing_check') or {}
        yield {'when': datetime.fromisoformat(data['utc']).astimezone().strftime('%d %b %H:%M'),
               'person': data.get('person') or '-', 'kss': data.get('self_rating_kss'),
               'value': eyes.get('energy_value'), 'blink_ms': eyes.get('mean_blink_duration_ms'),
               'closed': eyes.get('perclos_without_blinks'), 'rate': eyes.get('blinks_per_minute'),
               'breathing': check.get('natural_breaths_per_minute'), 'difference': check.get('difference')}


def cell(value, pattern='{:.0f}'):
    return '-' if value is None else pattern.format(value)


def main():
    table = list(rows())
    if not table:
        print('No session with an eye minute yet. Run: guided_breathing.py --eyes')
        return
    print('when          person    self-rating   energy value   blink ms   closed %   blinks/min   breathing   vs usual')
    for r in table:
        print(f"{r['when']:<13} {r['person']:<9} {cell(r['kss'], '{}'):^11}   {cell(r['value']):^12}   "
              f"{cell(r['blink_ms']):^8}   {cell(None if r['closed'] is None else 100 * r['closed'], '{:.1f}'):^8}   "
              f"{cell(r['rate']):^10}   {cell(r['breathing'], '{:.1f}'):^9}   {cell(r['difference'], '{:+.1f}'):^8}")
    print('self-rating: 1 extremely alert ... 9 very sleepy.   energy value: 0 fatigued ... 100 energised (provisional).')
    pairs = [(r['kss'], r['value']) for r in table if r['kss'] is not None and r['value'] is not None]
    if len(pairs) >= 5 and len({k for k, _ in pairs}) > 1 and len({v for _, v in pairs}) > 1:
        from scipy.stats import spearmanr
        rho = spearmanr([k for k, _ in pairs], [v for _, v in pairs]).statistic
        print(f'Rank agreement between self-rating and energy value over {len(pairs)} sessions: {rho:+.2f} '
              '(-1 would be perfect: sleepier rating, lower value). Too few sessions to prove anything below about 20.')
    else:
        print(f'{len(pairs)} session(s) with both a self-rating and an energy value: too few to compare (5 needed for a first look).')


if __name__ == '__main__':
    main()
