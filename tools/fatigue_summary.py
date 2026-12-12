"""Every measurement with an eye minute, in one table, and the change between two of them.

This is how the fatigued-to-energised value gets checked. The self-rating (Karolinska Sleepiness
Scale, 1 extremely alert ... 9 very sleepy) is the reference; the eye value and the breathing rate
are the things being tested against it. A handful of sessions proves nothing either way.

  fatigue_summary.py                     the table of all measurements
  fatigue_summary.py compare             the change between each measurement and the one before it
  fatigue_summary.py compare --person A  only that person's measurements
"""
import argparse
import json
from datetime import datetime
from pathlib import Path
from eye_analysis import compare, describe_comparison, record_of

ROOT = Path(__file__).resolve().parent.parent / 'experiments'
SOURCES = (('guided', 'guided-*.json', 'exercise'), ('eyes', 'eyes-*.json', 'eyes only'),
           ('watch', 'check-*.json', 'work check'))


def sessions(person=None):
    """Every saved measurement that has eye numbers, oldest first."""
    found = []
    for folder, pattern, kind in SOURCES:
        for path in (ROOT / folder).glob(pattern):
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not (data.get('eyes') or {}).get('blink_count'):
                continue
            record = record_of(data)
            if person is not None and record['person'] != person:
                continue
            record.update(kind=kind, path=path, label=data.get('label', ''))
            found.append(record)
    return sorted(found, key=lambda r: r['utc'] or '')


def when(record):
    return datetime.fromisoformat(record['utc']).astimezone().strftime('%d %b %H:%M')


def cell(value, pattern='{:.0f}'):
    return '-' if value is None else pattern.format(value)


def table(records):
    print('when          person    kind        self-rating   energy value   blink ms   closed %   '
          'blinks/min   breathing')
    for r in records:
        print(f"{when(r):<13} {(r['person'] or '-'):<9} {r['kind']:<11} {cell(r['kss'], '{}'):^11}   "
              f"{cell(r['energy_value']):^12}   {cell(r['mean_blink_duration_ms']):^8}   "
              f"{cell(r['perclos_without_blinks'], '{:.1f}'):^8}   {cell(r['blinks_per_minute']):^10}   "
              f"{cell(r['natural_breaths_per_minute'], '{:.1f}'):^9}")
    print('self-rating: 1 extremely alert ... 9 very sleepy.   '
          'energy value: 0 fatigued ... 100 energised (provisional).')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', nargs='?', default='table', choices=['table', 'compare'])
    parser.add_argument('--person', default=None, help='Only this person\'s measurements.')
    args = parser.parse_args()
    records = sessions(args.person)
    if not records:
        print('No measurement with eye numbers yet. Run: guided_breathing.py --eyes   or   work_check.py')
        return
    table(records)

    if args.command == 'compare':
        print()
        people = sorted({r['person'] for r in records})
        pairs = 0
        for who in people:
            mine = [r for r in records if r['person'] == who]
            for earlier, later in zip(mine, mine[1:]):
                pairs += 1
                print(f"{who or 'unnamed'}:  {when(earlier)} ({earlier['kind']})  ->  "
                      f"{when(later)} ({later['kind']})")
                print('\n'.join(describe_comparison(compare(earlier, later), earlier, later)))
                print()
        if not pairs:
            print('Only one measurement so far, so there is nothing to compare. Run another one later '
                  '(half an hour is a good gap) and run this again.')
        return

    pairs = [(a, b) for who in {r['person'] for r in records}
             for a, b in zip([r for r in records if r['person'] == who],
                             [r for r in records if r['person'] == who][1:])]
    if pairs:
        print(f'{len(pairs)} pair(s) to compare. See: fatigue_summary.py compare')
    both = [r for r in records if r['kss'] is not None and r['energy_value'] is not None]
    if len(both) >= 5 and len({r['kss'] for r in both}) > 1 and len({r['energy_value'] for r in both}) > 1:
        from scipy.stats import spearmanr
        rho = spearmanr([r['kss'] for r in both], [r['energy_value'] for r in both]).statistic
        print(f'Rank agreement between self-rating and energy value over {len(both)} measurements: {rho:+.2f} '
              '(-1 would be perfect: sleepier rating, lower value). Too few to prove anything below about 20.')
    else:
        print(f'{len(both)} measurement(s) with both a self-rating and an energy value: too few to compare '
              '(5 needed for a first look).')


if __name__ == '__main__':
    main()
