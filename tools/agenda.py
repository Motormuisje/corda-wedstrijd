"""Your tasks for the day, sorted against the energy you are predicted to have.

Each task gets an intensity from 1 (light) to 5 (demanding). The day gets a predicted energy curve
(see energy_curve.py): the published pattern for people in general, bent towards your own
measurements as they accumulate. The plan then puts the demanding work where the energy is predicted
to be, and leaves the light work for the dip.

Nothing here is a measurement. The prediction is a default shape until you have measured yourself
across enough of the day, and the plan is only as good as the intensities you typed in.

  agenda.py add "Write the report" --intensity 5 --minutes 90
  agenda.py add "Email" -i 2 -m 30
  agenda.py add "Lecture" -i 3 -m 60 --at 14:00         fixed, cannot be moved
  agenda.py add "Submit form" -i 1 -m 15 --by 12:00     must be finished by then
  agenda.py list
  agenda.py done 3                                      mark finished (or: remove 3)
  agenda.py settings --wake 07:00 --chronotype evening --day 08:30-18:00
  agenda.py plan                                        the sorted day
  agenda.py curve                                       just the predicted energy curve
"""
import argparse
import json
from datetime import datetime
from pathlib import Path
import energy_curve as curve
import fatigue_summary

STORE = Path(__file__).resolve().parent.parent / 'data' / 'agenda.json'
SLOT_H = 0.25                               # the plan places work on quarter hours
INTENSITY = {1: 'light', 2: 'easy', 3: 'normal', 4: 'hard', 5: 'demanding'}
DEFAULTS = {'wake': '07:00', 'chronotype': 'intermediate', 'day_start': '08:00', 'day_end': '18:00'}


def load():
    if not STORE.exists():
        return {'people': {}, 'tasks': [], 'next_id': 1}
    data = json.loads(STORE.read_text(encoding='utf-8'))
    data.setdefault('people', {})
    data.setdefault('tasks', [])
    data.setdefault('next_id', 1 + max([t['id'] for t in data['tasks']], default=0))
    return data


def save(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, indent=2), encoding='utf-8')


def settings_for(data, person):
    return {**DEFAULTS, **data['people'].get(person, {})}


def open_tasks(data, person):
    return [t for t in data['tasks'] if t['person'] == person and not t['done']]


def plan_day(tasks, setup, measurements):
    """Put the demanding work where the energy is predicted to be. Fixed times are placed first."""
    start_h, end_h = curve.hours(setup['day_start']), curve.hours(setup['day_end'])
    wake_h, chronotype = curve.hours(setup['wake']), setup['chronotype']
    slots = int(round((end_h - start_h) / SLOT_H))
    if slots <= 0:
        return [], list(tasks), []
    energy = [curve.predict(start_h + (i + 0.5) * SLOT_H, measurements, wake_h, chronotype)
              for i in range(slots)]
    taken = [None] * slots

    def slot_of(at_h):
        return int(round((at_h - start_h) / SLOT_H))

    def length(task):
        return max(1, int(round(task['minutes'] / 60 / SLOT_H)))

    placed, unplaced = [], []
    for task in [t for t in tasks if t.get('at')]:                 # fixed appointments win their slots
        first, count = slot_of(curve.hours(task['at'])), length(task)
        if first < 0 or first + count > slots or any(taken[first:first + count]):
            unplaced.append({**task, 'why': 'its fixed time is outside the day or already taken'})
            continue
        for i in range(first, first + count):
            taken[i] = task['id']
        placed.append({**task, 'slot': first, 'slots': count})

    # Demanding work belongs at the top of the day's curve and light work at the bottom, so each
    # task aims at the energy level that matches its intensity rather than simply at the best slot.
    # Without this, light tasks fill the peak just because they were placed after the hard ones.
    low = min(e['value'] for e in energy)
    high = max(e['value'] for e in energy)
    flexible = sorted([t for t in tasks if not t.get('at')],
                      key=lambda t: (-t['intensity'], -t['minutes']))
    for task in flexible:
        count = length(task)
        last = slots if not task.get('by') else slot_of(curve.hours(task['by']))
        target = low + (high - low) * (task['intensity'] - 1) / 4
        best, best_score = None, None
        for first in range(0, min(last, slots) - count + 1):
            if any(taken[first:first + count]):
                continue
            mean = sum(energy[i]['value'] for i in range(first, first + count)) / count
            score = -abs(mean - target)                   # closest to the level this task deserves
            if best_score is None or score > best_score + 1e-9:
                best, best_score = first, score
        if best is None:
            unplaced.append({**task, 'why': 'no free stretch long enough'
                            + (' before its deadline' if task.get('by') else '') + ' in the day'})
            continue
        for i in range(best, best + count):
            taken[i] = task['id']
        placed.append({**task, 'slot': best, 'slots': count})
    return sorted(placed, key=lambda p: p['slot']), unplaced, energy


def show_plan(data, person):
    setup = settings_for(data, person)
    records = fatigue_summary.sessions(person or '')
    measurements = curve.measurements_from(records)
    tasks = open_tasks(data, person)
    placed, unplaced, energy = plan_day(tasks, setup, measurements)
    if not energy:
        print('The working day is empty: check agenda.py settings --day 08:00-18:00')
        return
    start_h = curve.hours(setup['day_start'])
    share = max(e['personal_share'] for e in energy)
    best = max(energy, key=lambda e: e['value'])
    worst = min(energy, key=lambda e: e['value'])
    print(f"PLAN FOR {person or 'you'}   {datetime.now().strftime('%A %d %B')}")
    print(f"  awake {setup['wake']}, {setup['chronotype']} type, day {setup['day_start']}-{setup['day_end']}")
    print(f"  energy predicted from the published day-curve, {share * 100:.0f} % bent towards your own "
          f"measurements ({len(measurements)} so far)")
    print(f"  best around {best['clock']} ({best['value']:.0f}), lowest around {worst['clock']} "
          f"({worst['value']:.0f})")
    print()
    by_slot = {p['slot']: p for p in placed}
    running = {}
    for i, e in enumerate(energy):
        starts = i in by_slot
        if starts:
            task = by_slot[i]
            running = {'until': i + task['slots']}
            label = (f"{task['name']}  ({INTENSITY[task['intensity']]} {task['intensity']}, "
                     f"{task['minutes']} min{', fixed' if task.get('at') else ''})")
        elif running and i < running['until']:
            label = '  ...'
        else:
            # Only worth pointing out when the day actually has a dip to speak of.
            label = ('-- lowest point of the day: keep it light, or take the break here --'
                     if e is worst and best['value'] - worst['value'] >= 3 else '')
        if starts or i % 2 == 0:                        # every half hour, plus anything starting between
            print(f"  {curve.clock(start_h + i * SLOT_H)}  {curve.bar(e['value'])}  {e['value']:4.0f}   {label}")
    if unplaced:
        print()
        print('  DID NOT FIT:')
        for task in unplaced:
            print(f"    {task['name']} ({task['minutes']} min): {task['why']}")
    print()
    print('  The intensities are yours; the curve is a published default until you have measured '
          'yourself across the day.')
    if share < 0.2:
        print('  Run the opening exercise and a few checks at different hours to make it yours.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--person', default='', help='Short name, the same one the measurements use.')
    subs = parser.add_subparsers(dest='command')
    add = subs.add_parser('add', help='Add a task.')
    add.add_argument('name')
    add.add_argument('-i', '--intensity', type=int, choices=range(1, 6), required=True,
                     help='1 light, 2 easy, 3 normal, 4 hard, 5 demanding.')
    add.add_argument('-m', '--minutes', type=int, required=True)
    add.add_argument('--at', default=None, help='Fixed start, HH:MM. It will not be moved.')
    add.add_argument('--by', default=None, help='Must be finished by HH:MM.')
    for name, help_text in (('done', 'Mark a task finished.'), ('remove', 'Delete a task.')):
        one = subs.add_parser(name, help=help_text)
        one.add_argument('id', type=int)
    subs.add_parser('list', help='Show the open tasks.')
    subs.add_parser('plan', help='The day, sorted against predicted energy.')
    subs.add_parser('curve', help='Just the predicted energy curve.')
    setup = subs.add_parser('settings', help='Waking time, chronotype and working hours.')
    setup.add_argument('--wake', default=None, help='HH:MM')
    setup.add_argument('--chronotype', default=None, choices=sorted(curve.CHRONOTYPE_SHIFT_H))
    setup.add_argument('--day', default=None, help='Working hours, e.g. 08:30-18:00')
    args = parser.parse_args()
    data, person = load(), args.person
    try:
        return run(args, data, person)
    except ValueError as problem:                        # a mistyped time, said plainly
        print(problem)


def run(args, data, person):

    if args.command == 'add':
        for field in ('at', 'by'):
            if getattr(args, field):
                curve.hours(getattr(args, field))                 # fails now if it is not HH:MM
        task = {'id': data['next_id'], 'person': person, 'name': args.name, 'intensity': args.intensity,
                'minutes': args.minutes, 'at': args.at, 'by': args.by, 'done': False,
                'added': datetime.now().astimezone().isoformat()}
        data['tasks'].append(task)
        data['next_id'] += 1
        save(data)
        print(f"added {task['id']}: {task['name']} ({INTENSITY[task['intensity']]}, {task['minutes']} min)")
    elif args.command in ('done', 'remove'):
        match = [t for t in data['tasks'] if t['id'] == args.id]
        if not match:
            print(f'No task {args.id}.')
            return
        if args.command == 'done':
            match[0]['done'] = True
        else:
            data['tasks'].remove(match[0])
        save(data)
        print(f"{args.command}: {match[0]['name']}")
    elif args.command == 'settings':
        mine = data['people'].setdefault(person, {})
        if args.wake:
            mine['wake'] = curve.clock(curve.hours(args.wake))
        if args.chronotype:
            mine['chronotype'] = args.chronotype
        if args.day:
            parts = args.day.split('-')
            if len(parts) != 2:
                raise ValueError(f'"{args.day}" is not a range of working hours. Write it as 08:00-18:00.')
            mine['day_start'] = curve.clock(curve.hours(parts[0]))
            mine['day_end'] = curve.clock(curve.hours(parts[1]))
        save(data)
        now = settings_for(data, person)
        print(f"{person or 'you'}: awake {now['wake']}, {now['chronotype']} type, "
              f"day {now['day_start']}-{now['day_end']}")
    elif args.command == 'curve':
        setup_now = settings_for(data, person)
        measurements = curve.measurements_from(fatigue_summary.sessions(person or ''))
        print(f"Predicted energy for {person or 'you'}: awake {setup_now['wake']}, "
              f"{setup_now['chronotype']} type, {len(measurements)} of your own measurements")
        print('\n'.join(curve.describe_day(curve.hours(setup_now['wake']), 23.0, measurements=measurements,
                                           wake_h=curve.hours(setup_now['wake']),
                                           chronotype=setup_now['chronotype'])))
    elif args.command == 'plan':
        show_plan(data, person)
    else:
        tasks = open_tasks(data, person)
        if not tasks:
            print('No open tasks. Add one: agenda.py add "Write the report" -i 5 -m 90')
            return
        for task in sorted(tasks, key=lambda t: (-t['intensity'], t['id'])):
            when = f"  at {task['at']}" if task.get('at') else (f"  by {task['by']}" if task.get('by') else '')
            print(f"  {task['id']:3d}  {INTENSITY[task['intensity']]:<10} {task['minutes']:4d} min   "
                  f"{task['name']}{when}")


if __name__ == '__main__':
    main()
