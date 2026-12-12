"""Short level check: how strongly does each test pitch arrive at the microphone?

Plays one-second tones at several pitches (same low digital level as the trials)
and reports the received level per pitch and per speaker volume. Nothing is saved
except these numbers; no raw microphone audio.

  tone_check.py                    at the current speaker volume
  tone_check.py --volumes 38,75    at each listed volume, then restore the old one
"""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import speaker_volume
from acoustic_breath_trial import FS, LEVEL, MIC_NAME, SPEAKER_NAME

OUT_DIR = Path(__file__).resolve().parent.parent / 'experiments' / 'acoustic-probe'
PITCHES = [19000, 19500, 20000, 20500, 21000, 21500, 22000]
SLOT_S, LEAD_S = 1.1, 1.0


def one_pass():
    import sounddevice as sd
    devices, hosts = sd.query_devices(), sd.query_hostapis()

    def device(name, direction):
        matches = [i for i, d in enumerate(devices) if d['name'] == name
                   and hosts[d['hostapi']]['name'] == 'Windows WASAPI'
                   and d['max_' + direction + '_channels'] >= 2]
        if len(matches) != 1:
            raise RuntimeError('Built-in audio device is not uniquely available: ' + name)
        return matches[0]

    total = int(round((LEAD_S + SLOT_S * len(PITCHES) + 1.0) * FS))
    output = np.zeros((total, 2), dtype=np.float32)
    n = FS                                                     # one-second tone per pitch
    fade = int(0.05 * FS)
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fade))
    for index, pitch in enumerate(PITCHES):
        start = int(round((LEAD_S + SLOT_S * index) * FS))
        wave = LEVEL * np.sin(2 * np.pi * pitch * np.arange(n) / FS)
        wave[:fade] *= ramp
        wave[-fade:] *= ramp[::-1]
        output[start:start + n] = wave[:, None]
    try:
        recording = sd.playrec(output, samplerate=FS, channels=2, dtype='float32',
                               device=(device(MIC_NAME, 'input'), device(SPEAKER_NAME, 'output')),
                               latency='high', blocking=True)
        status = str(sd.get_status())
    finally:
        sd.stop()

    def level_db(pitch, start_s, end_s):
        a, b = int(start_s * FS), int(end_s * FS)
        reference = np.exp(-2j * np.pi * pitch * np.arange(a, b) / FS)
        amplitude = 2 * np.abs((recording[a:b] * reference[:, None]).mean(axis=0))
        return (20 * np.log10(np.maximum(amplitude, 1e-12))).tolist()

    rows = []
    for index, pitch in enumerate(PITCHES):
        start = LEAD_S + SLOT_S * index
        rows.append({'pitch_hz': pitch, 'tone_db': level_db(pitch, start + 0.45, start + 0.75),
                     'background_db': level_db(pitch, 0.2, 0.5)})
    return rows, status


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--volumes', default='', help='Speaker volumes in percent, e.g. 38,75. Default: leave as is.')
    args = parser.parse_args()
    volumes = [float(v) for v in args.volumes.split(',') if v.strip()] or [None]
    passes = []
    for volume in volumes:
        with speaker_volume.hold(volume) as held:
            rows, status = one_pass()
        passes.append({'speaker_volume_percent': held['during_percent'], 'audio_status': status, 'pitches': rows})
        print(f"speaker volume {held['during_percent']:g} %   (tone left / right, background left, in dB)")
        for row in rows:
            print(f"  {row['pitch_hz'] / 1000:5.1f} kHz   {row['tone_db'][0]:7.1f} {row['tone_db'][1]:7.1f}   "
                  f"background {row['background_db'][0]:7.1f}")
    after = speaker_volume.get()
    print(f'speaker volume now: {after[0]:g} %' + (' (muted)' if after[1] else ''))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / ('tone-check-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    path.write_text(json.dumps({'utc': datetime.now(timezone.utc).isoformat(), 'output_peak_dbfs': float(20 * np.log10(LEVEL)),
                                'passes': passes, 'note': 'Received tone level per pitch; no raw audio saved.'},
                               indent=2), encoding='utf-8')
    print('REPORT:', path)


if __name__ == '__main__':
    main()
