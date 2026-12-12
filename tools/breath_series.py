"""Bookkeeping for the repeated breathing trials. Plays and records nothing.

  record --count N [--partial] --said "what the participant wrote"
      Attach the participant's count to the newest counted trial that has none,
      then show the estimate that was saved before the count was known.
  summary
      Table of every trial, re-computed from the saved low-rate features with
      one method, plus series-summary.json.
"""
import argparse
import json
from datetime import datetime, timezone
import numpy as np
from acoustic_breath_trial import (OUT_DIR, feature_traces, lag_consensus, lag_consensus_v2, peak_estimate, rhythm_gate,
                                   spectral_summary)


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def measure(path, report):
    """Same analysis for old and new trials, from the saved 20 Hz features."""
    data = np.load(path.with_name(path.stem + '-features.npz'))
    ts, iq = data['time_s'], data['iq']
    start, end = report.get('analysis_start_s', 3), report.get('analysis_end_s', 42)
    use = (ts >= start) & (ts < end)
    amp = np.log(np.maximum(abs(iq[use]), 1e-12))
    left = peak_estimate(amp[:, 0], ts[use], start)
    right = peak_estimate(amp[:, 1], ts[use], start)
    summaries = {name: spectral_summary(trace) for name, trace in feature_traces(iq[use]).items()}
    fraction = summaries['left_log_amplitude']['peak_neighbourhood_fraction_of_0p05_to_3hz_power']
    gate = rhythm_gate(left, fraction)
    gate['lag_consensus'] = lag_consensus(summaries, end - start)
    gate['lag_consensus_v2'] = lag_consensus_v2(summaries, end - start)
    return left, right, gate, end - start


def record(args):
    pending = []
    for path in sorted(OUT_DIR.glob('breath-trial-*.json')):
        reference = load(path).get('counted_reference')
        if reference and reference.get('user_count') is None and not reference.get('control_no_person'):
            pending.append(path)
    if not pending:
        raise SystemExit('No counted trial is waiting for a count.')
    if args.trial:
        chosen = [p for p in pending if args.trial in p.name]
        if len(chosen) != 1:
            raise SystemExit('No single waiting trial matches: ' + args.trial)
        path = chosen[0]
    else:
        path = pending[-1]
    report = load(path)
    left, right, gate, _ = measure(path, report)
    reference = report['counted_reference']
    reference.update({'user_count': args.count, 'partial_breath_at_stop': bool(args.partial),
                      'user_report_verbatim': args.said,
                      'count_recorded_utc': datetime.now(timezone.utc).isoformat(),
                      'reference_kind': 'Participant self-count, reported after the estimate was saved'})
    report['count_comparison'] = {
        'algorithmic_peak_count_before_user_report': left['peak_count'],
        'reported_completed_count': args.count,
        'count_difference': left['peak_count'] - args.count,
        'algorithm_retuned_after_user_report': False,
        'note': 'Aggregate counts only; no synchronized reference for individual breaths.'}
    path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'trial': path.name, 'condition': report.get('condition'),
                      'estimate_left': left['peak_count'], 'estimate_right': right['peak_count'],
                      'participant_count': args.count, 'partial_breath_at_stop': bool(args.partial),
                      'difference': left['peak_count'] - args.count,
                      'regular_rhythm': gate['regular_rhythm'], 'gap_cv': gate['left_gap_cv'],
                      'band_fraction': gate['left_band_fraction'],
                      'count_range_over_prominence': gate['count_range_over_prominence'],
                      'second_estimator': gate['lag_consensus'],
                      'third_estimator': gate['lag_consensus_v2'],
                      'still_waiting': [p.name for p in pending if p != path]}, indent=2))


def summary(_args):
    rows = []
    for path in sorted(OUT_DIR.glob('breath-trial-*.json')):
        report = load(path)
        left, right, gate, seconds = measure(path, report)
        reference = report.get('counted_reference') or {}
        count = reference.get('user_count')
        rows.append({'trial': path.stem.replace('breath-trial-', ''),
                     'condition': report.get('condition') or 'unspecified',
                     'analysed_s': seconds, 'peaks_left': left['peak_count'], 'peaks_right': right['peak_count'],
                     'count_range_over_prominence': gate['count_range_over_prominence'],
                     'gap_cv': gate['left_gap_cv'], 'band_fraction': gate['left_band_fraction'],
                     'regular_rhythm': gate['regular_rhythm'], 'participant_count': count,
                     'partial_breath_at_stop': reference.get('partial_breath_at_stop'),
                     'difference': None if count is None else left['peak_count'] - count,
                     'lag_estimate': gate['lag_consensus']['estimated_breaths_in_interval'],
                     'lag_features_agreeing': gate['lag_consensus']['features_within_10_percent_of_median'],
                     'lag_consistent': gate['lag_consensus']['consistent'],
                     'v2_estimate': gate['lag_consensus_v2']['estimated_breaths_in_interval'],
                     'v2_features_agreeing': gate['lag_consensus_v2']['features_within_10_percent_of_median'],
                     'v2_consistent': gate['lag_consensus_v2']['consistent'],
                     'hold_ratio': (report.get('hold_test') or {}).get('holding_over_breathing_before')})
    print(f"{'trial':17} {'condition':24} {'L':>3} {'R':>3} {'range':>7} {'gapCV':>6} {'band':>5} {'regular':>8} {'you':>4} {'diff':>5} {'hold':>5} {'lag-est':>8} {'agree':>6} {'v2-est':>7} {'v2':>4}")
    for r in rows:
        show = lambda v, f='{}': '-' if v is None else f.format(v)
        print(f"{r['trial']:17} {r['condition'][:24]:24} {r['peaks_left']:>3} {r['peaks_right']:>3} "
              f"{'-'.join(map(str, r['count_range_over_prominence'])):>7} {show(r['gap_cv'], '{:.2f}'):>6} "
              f"{r['band_fraction']:>5.2f} {('yes' if r['regular_rhythm'] else 'no'):>8} "
              f"{show(r['participant_count']):>4} {show(r['difference'], '{:+d}'):>5} {show(r['hold_ratio'], '{:.2f}'):>5} "
              f"{r['lag_estimate']:>8.1f} {str(r['lag_features_agreeing']) + '/5':>6} "
              f"{show(r['v2_estimate'], '{:.1f}'):>7} {str(r['v2_features_agreeing']) + '/5':>4}")
    out = OUT_DIR / 'series-summary.json'
    out.write_text(json.dumps({'written_utc': datetime.now(timezone.utc).isoformat(), 'trials': rows}, indent=2),
                   encoding='utf-8')
    print('SUMMARY:', out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    rec = sub.add_parser('record')
    rec.add_argument('--count', type=int, required=True)
    rec.add_argument('--partial', action='store_true', help='A further breath was under way at the stop signal.')
    rec.add_argument('--said', default='')
    rec.add_argument('--trial', help='Part of the file name, e.g. 102737Z; default is the newest waiting trial.')
    rec.set_defaults(run=record)
    sub.add_parser('summary').set_defaults(run=summary)
    args = parser.parse_args()
    args.run(args)


if __name__ == '__main__':
    main()
