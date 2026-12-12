"""Pull the real recordings the animation shows out of the session files, into explainer_data.json.

Run with the project's Python:  .venv/Scripts/python.exe blender/extract_signals.py
The lines are the project's own five traces, band-limited to the 6-36 breaths per minute the method
can see, and scaled to the same height. Nothing is redrawn by hand.
"""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfiltfilt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from acoustic_breath_trial import feature_traces, lag_consensus_v2, spectral_summary  # noqa: E402

GUIDED = ROOT / 'experiments' / 'guided'
SEATED = 'guided-20261212T131708Z'       # quiet room, block paced at 13 per minute: the clearest of all blocks
EMPTY = 'guided-20261212T111305Z'        # empty chair, the free block
EYES = 'guided-20261212T121230Z'         # the first camera minute


def block(stem, number):
    report = json.loads((GUIDED / f'{stem}.json').read_text(encoding='utf-8'))
    data = np.load(GUIDED / f'{stem}-features.npz')
    b = report['blocks'][number]
    t = data['time_s']
    use = (t >= b['analysis_start_s']) & (t < b['analysis_end_s'])
    traces = feature_traces(data[f"iq_{report['analysed_carrier_hz']}"][use])
    summaries = {k: spectral_summary(v) for k, v in traces.items()}
    check = lag_consensus_v2(summaries, b['analysis_end_s'] - b['analysis_start_s'])
    sos = butter(2, (0.1, 0.6), 'bandpass', fs=20, output='sos')
    out = {}
    for name, v in traces.items():
        y = sosfiltfilt(sos, np.asarray(v, float) - np.mean(v))
        out[name] = [round(float(x), 4) for x in y / np.percentile(abs(y), 98)]
    print(stem, b['kind'], b['estimated_breaths_per_minute'], b['features_agreeing'], json.dumps(check, default=float))
    return {'session': stem, 'kind': b['kind'], 'rate': b['estimated_breaths_per_minute'],
            'agreeing': b['features_agreeing'], 'reading_given': b['reading_given'], 'check': check, 'traces': out}


def eyes():
    data = np.load(GUIDED / f'{EYES}-features.npz')
    report = json.loads((GUIDED / f'{EYES}.json').read_text(encoding='utf-8'))
    e = report['eyes']
    ear = (data['eye_ear_left'] + data['eye_ear_right']) / 2
    openness = (ear - e['closed_level']) / (e['open_level'] - e['closed_level'])
    t = data['eye_time_s'] - data['eye_time_s'][0]
    return {'session': EYES, 'time_s': [round(float(x), 3) for x in t],
            'openness': [round(float(x), 3) for x in openness],
            'mean_blink_ms': e['mean_blink_duration_ms'], 'fps': e['frames_per_second']}


out = {'seated': block(SEATED, 0), 'empty': block(EMPTY, 3), 'eyes': eyes()}
path = Path(__file__).with_name('explainer_data.json')
path.write_text(json.dumps(out, default=float), encoding='utf-8')
print('wrote', path, path.stat().st_size, 'bytes')
