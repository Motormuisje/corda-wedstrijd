"""Brief low-level acoustic-path test; stores measurements, not microphone audio.

This detects a carrier in the microphone input. It cannot establish that the
carrier arrived acoustically, resolve chest echoes, or measure respiration.
Run only when the user has agreed to speaker playback and microphone capture.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import sounddevice as sd
from scipy.signal import welch


def db(value):
    return float(10 * np.log10(max(float(value), 1e-24)))


def main():
    rate = 48000
    frequency = 21000
    amplitude = 0.005  # -46 dBFS peak; does not specify acoustic sound pressure.
    devices = sd.query_devices()
    hosts = sd.query_hostapis()

    def find(name, direction):
        found = [i for i, d in enumerate(devices)
                 if d['name'] == name
                 and hosts[d['hostapi']]['name'] == 'Windows WASAPI'
                 and d['max_' + direction + '_channels'] >= 2]
        if len(found) != 1:
            raise RuntimeError('Expected exactly one built-in device: ' + name)
        return found[0]

    mic = find('Microphone Array (Realtek(R) Audio)', 'input')
    speaker = find('Speakers (Realtek(R) Audio)', 'output')
    sd.check_input_settings(device=mic, channels=2, samplerate=rate)
    sd.check_output_settings(device=speaker, channels=2, samplerate=rate)

    output = np.zeros((8 * rate, 2), dtype=np.float32)
    t = np.arange(rate) / rate
    envelope = np.ones(rate)
    fade = int(0.05 * rate)
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fade))
    envelope[:fade] = ramp
    envelope[-fade:] = ramp[::-1]
    tone = amplitude * envelope * np.sin(2 * np.pi * frequency * t)
    for start in [2, 4, 6]:
        output[start * rate:(start + 1) * rate] = tone[:, None]

    print('Starting 8-second capture: 21 kHz bursts at seconds 2, 4, 6.', flush=True)
    try:
        recorded = sd.playrec(output, samplerate=rate, channels=2,
                              dtype='float32', device=(mic, speaker),
                              latency='high', blocking=True)
        status = str(sd.get_status())
    finally:
        sd.stop()

    def measure(start, end):
        samples = recorded[int(start * rate):int(end * rate)]
        f, power = welch(samples, fs=rate, nperseg=8192, axis=0)
        width = f[1] - f[0]
        carrier = abs(f - frequency) <= 75
        nearby = (abs(f - frequency) >= 200) & (abs(f - frequency) <= 600)
        band = np.sum(power[carrier], axis=0) * width
        floor = np.median(power[nearby], axis=0) * np.count_nonzero(carrier) * width
        return {
            'start_s': start, 'end_s': end,
            'rms_dbfs': [db(x) for x in np.mean(samples.astype(float) ** 2, axis=0)],
            'carrier_band_dbfs': [db(x) for x in band],
            'carrier_above_nearby_floor_db': [db(a) - db(b) for a, b in zip(band, floor)],
            'peak_frequency_near_carrier_hz': [float(f[carrier][np.argmax(power[carrier, ch])]) for ch in range(2)]
        }

    off = [measure(a, b) for a, b in [(1.0, 1.7), (3.3, 3.9), (5.3, 5.9), (7.3, 7.9)]]
    on = [measure(start + 0.3, start + 0.9) for start in [2, 4, 6]]
    baseline = np.median([w['carrier_band_dbfs'] for w in off], axis=0)
    for w in on:
        w['carrier_above_off_median_db'] = (np.array(w['carrier_band_dbfs']) - baseline).tolist()

    report = {
        'utc': datetime.now(timezone.utc).isoformat(),
        'input': devices[mic]['name'], 'output': devices[speaker]['name'],
        'sample_rate': rate, 'carrier_hz': frequency,
        'output_peak_dbfs': float(20 * np.log10(amplitude)),
        'windows_volume_changed': False, 'capture_seconds': 8,
        'playback_seconds': 3, 'audio_status': status,
        'recording_peak': float(np.max(np.abs(recorded))),
        'off_windows': off, 'on_windows': on,
        'limits': 'Carrier-path test only; no proof of acoustic rather than electrical coupling, chest echoes, breathing, or inaudibility. No raw microphone audio saved.'
    }
    folder = Path(__file__).resolve().parent.parent / 'experiments' / 'acoustic-probe'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ('probe-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    print('REPORT:', path)


if __name__ == '__main__':
    main()
