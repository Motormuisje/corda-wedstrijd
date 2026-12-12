"""Standalone preview of the breathing-sequence screen.

Shows the UI only: no sound, no microphone, nothing saved. Needs Python with
numpy and tkinter, plus pacer_window.py from this folder.

  pacer_demo.py                       the full sequence at normal speed (about 3.5 minutes)
  pacer_demo.py --speed 10            the same, ten times faster
  pacer_demo.py --freeze 10.9         hold one moment for 6 seconds (time in seconds into the sequence)
  pacer_demo.py --paces 12,18,free    other paces in breaths per minute; "free" is a natural-breathing block
  pacer_demo.py --count-free          free block asks the person to count their breaths

Esc closes the window.
"""
import argparse
import math
import time
from pacer_window import PacerWindow

SETTLE_S, GAP_S, TAIL_S = 10, 4, 3      # countdown, pause between blocks, closing screen
INHALE_FRACTION = 0.4                   # breathing in takes 40 % of each cycle
COUNT_FREE = False


def make_schedule(paces, block_s):
    blocks, t = [], SETTLE_S
    for pace in paces:
        blocks.append({'kind': 'free' if pace is None else 'paced', 'breaths_per_minute': pace,
                       'start_s': t, 'end_s': t + block_s})
        t += block_s + GAP_S
    return blocks, int(math.ceil(t - GAP_S + TAIL_S))


def ease(x):
    return 0.5 - 0.5 * math.cos(math.pi * min(max(x, 0.0), 1.0))


def pacer_state(t, blocks):
    """What the screen shows at time t: circle size (0..1), texts, stage and cycle phase."""
    state = {'size': 0.3, 'headline': 'SETTLE IN', 'small': '', 'stage': None, 'pace': None, 'phase': None,
             'inhale': False}
    if t < blocks[0]['start_s']:
        state['small'] = f"SIT CLOSE TO THE SCREEN  /  STARTING IN {math.ceil(blocks[0]['start_s'] - t)}"
        return state
    for index, block in enumerate(blocks):
        if t < block['start_s']:
            free = block['kind'] == 'free'
            state.update(size=0.0, headline='RELEASE' if free else 'NEW PACE',
                         small='NEXT: BREATHE FREELY' if free else 'FOLLOW THE CIRCLE')
            return state
        if t < block['end_s']:
            state.update(stage=index, pace=block['breaths_per_minute'])
            if block['kind'] == 'free':
                state.update(size=0.5, headline='BREATHE FREELY',
                             small='COUNT YOUR BREATHS UNTIL THIS SCREEN CHANGES' if COUNT_FREE
                             else 'NO NEED TO FOLLOW ANYTHING')
                return state
            period = 60 / block['breaths_per_minute']
            phase = ((t - block['start_s']) % period) / period
            inhale = phase < INHALE_FRACTION
            size = (ease(phase / INHALE_FRACTION) if inhale
                    else 1 - ease((phase - INHALE_FRACTION) / (1 - INHALE_FRACTION)))
            state.update(size=size, headline='BREATHE IN' if inhale else 'BREATHE OUT', small='FOLLOW THE CIRCLE',
                         phase=phase, inhale=inhale)
            return state
    state.update(headline='COMPLETE', small='THANK YOU')
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--paces', default='15,10,7.5,free')
    parser.add_argument('--block-seconds', type=int, default=45)
    parser.add_argument('--speed', type=float, default=1.0)
    parser.add_argument('--freeze', type=float, default=None)
    parser.add_argument('--count-free', action='store_true')
    args = parser.parse_args()
    global COUNT_FREE
    COUNT_FREE = args.count_free
    paces = [None if p.strip() == 'free' else float(p) for p in args.paces.split(',')]
    blocks, total = make_schedule(paces, args.block_seconds)
    PacerWindow(pacer_state, INHALE_FRACTION, blocks, total).run(time.perf_counter(), args.speed, args.freeze)


if __name__ == '__main__':
    main()
