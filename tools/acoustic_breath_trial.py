"""One low-level 21 kHz feasibility trial, explicitly user-triggered.

Stores only low-rate carrier measurements, never raw microphone audio.
Periodic modulation is NOT a validated breathing or fatigue measurement.

Modes
  (default)   45 s, no cues.
  --counted   56 s. ONE beep = start counting breaths, TWO beeps = stop (45 s apart).
              The estimate is saved but not printed, so the participant's count
              cannot be influenced by it. Record the count with breath_series.py.
  --hold      56 s. ONE beep = breathe normally, LOW tone = hold breath (15 s),
              ONE beep = breathe again, TWO beeps = finished.
  --control   Marks a --counted run as a no-person control (estimate printed).
  --dry-run   No sound, no microphone: runs the analysis on a synthetic signal.
"""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from scipy import signal

FS, CARRIER, LEVEL = 48000, 21000, 0.005
MIC_NAME = 'Microphone Array (Realtek(R) Audio)'
SPEAKER_NAME = 'Speakers (Realtek(R) Audio)'
OUT_DIR = Path(__file__).resolve().parent.parent / 'experiments' / 'acoustic-probe'

# Frozen on 2026-12-12, before the repeated-trial series, from the first three
# recordings (seated: gap CV 0.09 and 0.11, band fraction 0.69 and 0.75;
# empty chair: gap CV 0.31, band fraction 0.12). Provisional, not validated.
GATE_MAX_GAP_CV = 0.20
GATE_MIN_BAND_FRACTION = 0.40
PROMINENCES = [0.04, 0.06, 0.08, 0.10]
HOLD_START_S, HOLD_END_S = 28, 43


def timing(mode):
    if mode == 'plain':
        return {'seconds': 45, 'tone': (2, 43), 'analysis': (3, 42)}
    return {'seconds': 56, 'tone': (6, 54), 'analysis': (8, 53)}


def build_output(mode):
    plan = timing(mode)
    tone_start, tone_end = plan['tone']
    output = np.zeros((FS * plan['seconds'], 2), dtype=np.float32)
    t = np.arange((tone_end - tone_start) * FS) / FS
    wave = LEVEL * np.sin(2 * np.pi * CARRIER * t)
    fade = int(0.1 * FS)
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fade))
    wave[:fade] *= ramp
    wave[-fade:] *= ramp[::-1]
    output[tone_start * FS:tone_end * FS] = wave[:, None]

    def cue(at_s, hz=880, length_s=0.18):
        n = int(length_s * FS)
        tone = 0.04 * np.sin(2 * np.pi * hz * np.arange(n) / FS)
        cue_fade = int(0.02 * FS)
        cue_ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, cue_fade))
        tone[:cue_fade] *= cue_ramp
        tone[-cue_fade:] *= cue_ramp[::-1]
        start = round(at_s * FS)
        output[start:start + n] += tone[:, None]

    if mode == 'counted':
        # Cue onsets are exactly 45 seconds apart in the same playback stream.
        for at in [8, 53, 53.35]:
            cue(at)
    elif mode == 'hold':
        cue(8)
        cue(HOLD_START_S, hz=330, length_s=0.6)
        cue(HOLD_END_S)
        for at in [53, 53.35]:
            cue(at)
    return output


def capture(output):
    import sounddevice as sd
    devices, hosts = sd.query_devices(), sd.query_hostapis()

    def device(name, direction):
        matches = [i for i, d in enumerate(devices) if d['name'] == name
                   and hosts[d['hostapi']]['name'] == 'Windows WASAPI'
                   and d['max_' + direction + '_channels'] >= 2]
        if len(matches) != 1:
            raise RuntimeError('Built-in audio device is not uniquely available: ' + name)
        return matches[0]

    mic, speaker = device(MIC_NAME, 'input'), device(SPEAKER_NAME, 'output')
    try:
        recording = sd.playrec(output, samplerate=FS, channels=2, dtype='float32',
                               device=(mic, speaker), latency='high', blocking=True)
        status = str(sd.get_status())
    finally:
        sd.stop()
    return recording, status


def synthetic_recording(mode):
    """Stand-in for the microphone: carrier with a 0.2 Hz, 15 % amplitude ripple."""
    plan = timing(mode)
    rng = np.random.default_rng(1)
    t = np.arange(FS * plan['seconds']) / FS
    ripple = 0.15 * np.sin(2 * np.pi * 0.2 * t)
    if mode == 'hold':
        ripple[(t >= HOLD_START_S + 1) & (t < HOLD_END_S)] = 0
    on = (t >= plan['tone'][0]) & (t < plan['tone'][1])
    mono = 0.02 * on * (1 + ripple) * np.sin(2 * np.pi * CARRIER * t + 0.4)
    stereo = np.stack([mono, 0.8 * mono], axis=1) + 2e-4 * rng.standard_normal((len(t), 2))
    return stereo.astype(np.float32)


def extract_iq(recording, carrier=CARRIER):
    """Synchronous I/Q in 10 ms blocks, anti-aliased and reduced to 20 Hz.

    The carrier must be a multiple of 100 Hz so every block holds whole cycles.
    """
    block = 480
    chunks = recording.reshape(-1, block, 2)
    reference = np.exp(-2j * np.pi * carrier * np.arange(block) / FS).astype(np.complex64)
    iq = (2 * np.einsum('bsc,s->bc', chunks, reference) / block).astype(np.complex64)
    times = (np.arange(len(iq)) + 0.5) / 100
    smooth_iq = signal.sosfiltfilt(signal.butter(4, 4, fs=100, output='sos'), iq, axis=0)[::5]
    return times, iq, times[::5], smooth_iq


def spectral_summary(values):
    clean = signal.detrend(values)
    f, p = signal.periodogram(clean, fs=20, window='hann')
    band = (f >= 0.1) & (f <= 0.6)
    k = np.where(band)[0][np.argmax(p[band])]
    near = abs(f - f[k]) <= 0.035
    broad = (f >= 0.05) & (f <= 3)
    ac = signal.correlate(clean, clean, mode='full', method='fft')[len(clean)-1:]
    lags = np.arange(len(ac)) / 20
    lag = (lags >= 1 / 0.6) & (lags <= 10)
    lag_indices = np.where(lag)[0]
    best_lag = lag_indices[np.argmax(ac[lag])]
    # A repeat time that is a real bump in the autocorrelation, not the edge of the search range.
    ac_peaks, _ = signal.find_peaks(ac)
    ac_peaks = [int(i) for i in ac_peaks if lag[i]]
    true_peak = max(ac_peaks, key=lambda i: ac[i]) if ac_peaks else None
    peak_list, _ = signal.find_peaks(p)
    peak_list = [int(i) for i in peak_list if broad[i]]
    peak_list.sort(key=lambda i: p[i], reverse=True)
    halves = []
    for half in np.array_split(values, 2):
        hf, hp = signal.periodogram(signal.detrend(half), fs=20, window='hann')
        hb = (hf >= 0.1) & (hf <= 0.6)
        halves.append(float(hf[hb][np.argmax(hp[hb])]))
    return {'candidate_hz': float(f[k]), 'candidate_cycles_per_minute': float(f[k] * 60),
            'frequency_bin_hz': float(f[1] - f[0]),
            'peak_neighbourhood_fraction_of_0p05_to_3hz_power': float(p[near].sum() / max(p[broad].sum(), 1e-24)),
            'autocorrelation_max_1p67_to_10s': float(ac[best_lag] / max(ac[0], 1e-24)),
            'autocorrelation_lag_s': float(lags[best_lag]),
            'autocorrelation_true_peak_lag_s': None if true_peak is None else float(lags[true_peak]),
            'half_trial_candidate_hz': halves,
            'top_broadband_peaks_hz': [float(f[i]) for i in peak_list[:5]],
            'detrended_std': float(np.std(clean))}


def peak_estimate(amp_channel, ts_use, analysis_start):
    """Same smoothing and peak settings as the first counted trial (unchanged)."""
    trace = signal.sosfiltfilt(signal.butter(3, 1, fs=20, output='sos'), signal.detrend(amp_channel))
    peaks, _ = signal.find_peaks(trace, distance=40, prominence=0.06)
    gaps = np.diff(ts_use[peaks])
    by_prominence = {}
    for prominence in PROMINENCES:
        found, _ = signal.find_peaks(trace, distance=40, prominence=prominence)
        by_prominence[f'{prominence:.2f}'] = int(len(found))
    return {'lowpass_hz': 1, 'minimum_spacing_s': 2, 'minimum_log_amplitude_prominence': 0.06,
            'peak_count': int(len(peaks)),
            'peak_times_after_start_beep_s': (ts_use[peaks] - analysis_start).tolist(),
            'gap_mean_s': float(np.mean(gaps)) if len(gaps) else None,
            'gap_cv': float(np.std(gaps) / np.mean(gaps)) if len(gaps) > 1 else None,
            'peak_count_by_prominence': by_prominence,
            'note': 'Exploratory signal peak count; not yet validated against breathing.'}


def rhythm_gate(left_estimate, left_band_fraction):
    """Is there a regular rhythm at all? The peak counter finds peaks in an empty room too."""
    cv = left_estimate['gap_cv']
    regular = cv is not None and cv <= GATE_MAX_GAP_CV and left_band_fraction >= GATE_MIN_BAND_FRACTION
    counts = list(left_estimate['peak_count_by_prominence'].values())
    return {'criteria': f'left gap CV <= {GATE_MAX_GAP_CV} and left band fraction >= {GATE_MIN_BAND_FRACTION}',
            'frozen': '2026-12-12, before the repeated-trial series; provisional',
            'left_gap_cv': cv, 'left_band_fraction': left_band_fraction,
            'regular_rhythm': bool(regular),
            'count_range_over_prominence': [min(counts), max(counts)]}


def feature_traces(z):
    amp = np.log(np.maximum(abs(z), 1e-12))
    phase = np.unwrap(np.angle(z), axis=0)
    diff_phase = np.unwrap(np.angle(z[:, 0] * z[:, 1].conj()))
    return {'left_log_amplitude': amp[:, 0], 'right_log_amplitude': amp[:, 1],
            'left_phase': phase[:, 0], 'right_phase': phase[:, 1],
            'differential_phase': diff_phase}


def lag_consensus(summaries, analysed_seconds):
    """Second estimator: the repeat time that most of the five measurements agree on.

    Defined on 2026-12-12 after trial 20261212T101647Z (people talking nearby), where
    the peak counter counted two bumps per breath. It was shaped on the two counted
    trials available then, so it only counts as tested on trials recorded afterwards.
    """
    lags = [float(s['autocorrelation_lag_s']) for s in summaries.values()]
    median = float(np.median(lags))
    agreeing = int(sum(abs(lag - median) <= 0.1 * median for lag in lags))
    return {'feature_lags_s': lags, 'median_lag_s': median,
            'features_within_10_percent_of_median': agreeing, 'consistent': agreeing >= 4,
            'estimated_breaths_in_interval': float(analysed_seconds / median),
            'defined': '2026-12-12 after trial 20261212T101647Z; untested on earlier trials'}


def lag_consensus_v2(summaries, analysed_seconds):
    """Third estimator: as lag_consensus, but a repeat time must be a true autocorrelation peak.

    Defined on 2026-12-12 after empty-chair trial 20261212T102919Z, where four of five
    measurements sat at the lower edge of the search range (1.7-1.8 s) and the earlier
    rule called that agreement. Shaped on the ten recordings available then; it only
    counts as tested on recordings made afterwards.
    """
    lags = [s['autocorrelation_true_peak_lag_s'] for s in summaries.values()]
    found = [float(lag) for lag in lags if lag is not None]
    if not found:
        return {'feature_lags_s': lags, 'median_lag_s': None, 'features_within_10_percent_of_median': 0,
                'consistent': False, 'estimated_breaths_in_interval': None}
    median = float(np.median(found))
    agreeing = int(sum(abs(lag - median) <= 0.1 * median for lag in found))
    return {'feature_lags_s': lags, 'median_lag_s': median,
            'features_within_10_percent_of_median': agreeing, 'consistent': agreeing >= 4,
            'estimated_breaths_in_interval': float(analysed_seconds / median),
            'defined': '2026-12-12 after trial 20261212T102919Z; untested on earlier trials'}


def hold_test(amp_left, ts_use):
    """Rhythm strength (0.1-0.6 Hz) while breathing versus while holding the breath."""
    band = signal.sosfiltfilt(signal.butter(2, [0.1, 0.6], btype='band', fs=20, output='sos'),
                              signal.detrend(amp_left))
    segments = {'breathing_before': (10, HOLD_START_S - 1), 'holding': (HOLD_START_S + 3, HOLD_END_S),
                'breathing_after': (HOLD_END_S + 2, 53)}
    rms = {name: float(np.sqrt(np.mean(band[(ts_use >= a) & (ts_use < b)] ** 2)))
           for name, (a, b) in segments.items()}
    return {'segments_s': segments, 'band_rms_0p1_to_0p6hz': rms,
            'holding_over_breathing_before': rms['holding'] / max(rms['breathing_before'], 1e-12),
            'note': 'Fixed before the first hold trial. Body sway and heartbeat continue during a hold.'}


def analyse(recording, mode):
    plan = timing(mode)
    (tone_start, tone_end), (analysis_start, analysis_end) = plan['tone'], plan['analysis']
    seconds = plan['seconds']
    times, iq, ts, smooth_iq = extract_iq(recording)
    active = (times >= analysis_start) & (times < analysis_end)
    off = ((times >= 0.5) & (times < tone_start - 0.3)) | ((times >= tone_end + 0.5) & (times < seconds - 0.3))
    carrier_gain = 10 * np.log10(np.maximum(np.mean(abs(iq[active]) ** 2, axis=0), 1e-24)
                                / np.maximum(np.mean(abs(iq[off]) ** 2, axis=0), 1e-24))
    use = (ts >= analysis_start) & (ts < analysis_end)
    z = smooth_iq[use]
    amp = np.log(np.maximum(abs(z), 1e-12))
    features = feature_traces(z)
    report = {'duration_s': seconds, 'carrier_hz': CARRIER, 'output_peak_dbfs': float(20 * np.log10(LEVEL)),
              'peak_recorded_sample': float(np.max(abs(recording))),
              'carrier_on_off_gain_db': carrier_gain.tolist(),
              'feature_rate_hz': 20, 'analysed_seconds': analysis_end - analysis_start,
              'analysis_start_s': analysis_start, 'analysis_end_s': analysis_end,
              'amplitude_channel_correlation': float(np.corrcoef(amp.T)[0, 1]),
              'features': {name: spectral_summary(value) for name, value in features.items()}}
    left = peak_estimate(amp[:, 0], ts[use], analysis_start)
    report['fixed_left_amplitude_peak_method'] = left
    report['right_amplitude_peak_method'] = peak_estimate(amp[:, 1], ts[use], analysis_start)
    report['provisional_rhythm_gate'] = rhythm_gate(
        left, report['features']['left_log_amplitude']['peak_neighbourhood_fraction_of_0p05_to_3hz_power'])
    report['lag_consensus'] = lag_consensus(report['features'], analysis_end - analysis_start)
    report['lag_consensus_v2'] = lag_consensus_v2(report['features'], analysis_end - analysis_start)
    if mode == 'hold':
        report['hold_test'] = hold_test(amp[:, 0], ts[use])
    return report, ts, smooth_iq


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--counted', action='store_true')
    parser.add_argument('--hold', action='store_true')
    parser.add_argument('--control', action='store_true')
    parser.add_argument('--label', default=None, help='Condition, e.g. "upright normal".')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if args.counted and args.hold:
        parser.error('Choose --counted or --hold, not both.')
    mode = 'counted' if args.counted else 'hold' if args.hold else 'plain'
    blind = mode == 'counted' and not args.control and not args.dry_run

    if args.dry_run:
        print('DRY RUN: no sound, no microphone. Synthetic signal only.', flush=True)
        build_output(mode)
        recording, status = synthetic_recording(mode), 'dry-run'
    else:
        if mode == 'counted':
            print('Settle for 8 seconds. ONE beep: count silently. TWO beeps: stop. Interval: 45 seconds.', flush=True)
        elif mode == 'hold':
            print('ONE beep: breathe normally. LOW tone: hold. ONE beep: breathe again. TWO beeps: finished.', flush=True)
        else:
            print('MEASUREMENT STARTING: 45 seconds. Breathe normally; remain still.', flush=True)
        recording, status = capture(build_output(mode))
        print('MEASUREMENT FINISHED. Sound stopped; analysing carrier only.', flush=True)

    report, ts, smooth_iq = analyse(recording, mode)
    default_condition = {'counted': 'counted_seated', 'hold': 'breath_hold', 'plain': 'unspecified'}[mode]
    report = {'utc': datetime.now(timezone.utc).isoformat(), 'mode': mode,
              'condition': args.label or default_condition,
              'input': MIC_NAME, 'output': SPEAKER_NAME, 'audio_status': status, **report}
    report['limitations'] = [
        'Self-count or self-paced reference only; no instrumented breath timing.',
        'The peak counter also returns peaks with nobody present; a count is only meaningful with a regular rhythm.',
        'Continuous tone cannot separate chest echoes from direct leakage or other reflectors.',
        'Audio processing, clock drift and motion can create modulation.',
        'Candidate spectral peaks are not measured respiratory rates.',
        'No raw microphone audio is saved.']
    if mode == 'counted':
        report['counted_reference'] = {'interval_seconds': 45, 'start_beep_s': 8, 'stop_beep_s': 53,
                                       'user_count': None, 'control_no_person': bool(args.control)}
    if args.dry_run:
        print(json.dumps(report, indent=2))
        return

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = 'breath-trial-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    path = OUT_DIR / (stem + '.json')
    path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    np.savez_compressed(OUT_DIR / (stem + '-features.npz'), time_s=ts, iq=smooth_iq)
    if blind:
        # Signal-quality facts only: nothing here reveals the estimated count or rate.
        print(json.dumps({k: report[k] for k in ['utc', 'condition', 'audio_status', 'peak_recorded_sample',
                                                 'carrier_on_off_gain_db']}, indent=2))
        print('ESTIMATE SAVED, NOT SHOWN. Record the count: breath_series.py record --count N')
    else:
        print(json.dumps(report, indent=2))
    print('REPORT:', path)


if __name__ == '__main__':
    main()
