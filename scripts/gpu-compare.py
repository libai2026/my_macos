#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare three pad-gpu intervals in A / B / restored-A order, offline."""
import argparse
import json
from pathlib import Path
import re

COUNTERS = {'accounted_ms', 'awake_ms', 'busy_us', 'low_busy_us', 'submits', 'low_submits', 'bursts'}
DISPLAY = {'busy_pct', 'asleep_pct', 'awake_busy_pct', 'busy_us_per_submit',
           'submits_per_s', 'vote_ge_967_mhz_pct', 'awake_vote_mhz'}


def sample(path):
    with path.open('rb') as f:
        raw = f.read(8193)
    if len(raw) > 8192:
        raise ValueError
    fields, votes = {}, {}
    for line in raw.decode('ascii').splitlines():
        key, sep, value = line.partition('=')
        if not sep or not key.startswith('gpu_') or key[4:] in fields:
            raise ValueError
        key = key[4:]
        if key in DISPLAY:
            # Rounded display values are never inputs to the comparison.
            if not re.fullmatch(r'unknown|[0-9]+\.[0-9]{2}', value):
                raise ValueError
            fields[key] = None
            continue
        level = re.fullmatch(r'vote_([1-9][0-9]{0,8})_mhz_ms', key)
        if not (level or key in COUNTERS) or not re.fullmatch(r'[0-9]{1,16}', value):
            raise ValueError
        n = int(value)
        if n >= 2**(32 if key in ('submits', 'low_submits', 'bursts') else 53):
            raise ValueError
        fields[key] = n
        if level:
            votes[int(level[1])] = n
    if not (COUNTERS | DISPLAY) <= fields.keys() or not 1 <= len(votes) <= 16:
        raise ValueError
    ms, busy, submits = (fields[k] for k in ('accounted_ms', 'busy_us', 'submits'))
    if not ms or busy > ms * 1000 or fields['awake_ms'] > ms or sum(votes.values()) != fields['awake_ms']:
        raise ValueError
    floor_ms = votes.get(734)
    awake = fields['awake_ms']
    return sorted(votes), ms, {
        'busy_pct': busy / (10 * ms),
        'submits_per_s': 1000 * submits / ms,
        'busy_us_per_submit': busy / submits if submits else None,
        'bursts_per_s': 1000 * fields['bursts'] / ms,
        'vote_734_mhz_pct': 100 * floor_ms / ms if floor_ms is not None else None,
        'vote_734_awake_pct': 100 * floor_ms / awake if floor_ms is not None and awake else None,
        'vote_ge_734_mhz_pct': 100 * sum(v for k, v in votes.items() if k >= 734) / ms,
        'vote_ge_967_mhz_pct': 100 * sum(v for k, v in votes.items() if k >= 967) / ms,
    }


def compare(paths):
    if len({(st.st_dev, st.st_ino) for st in map(Path.stat, paths)}) != 3:
        raise ValueError
    table, ms, baseline = sample(paths[0])
    report = {'a1': dict(baseline, accounted_ms=ms)}
    for label, path in zip(('b', 'a2'), paths[1:]):
        current, ms, metrics = sample(path)
        if current != table:
            raise ValueError
        report[label] = dict(metrics, accounted_ms=ms)
        report[label + '_vs_a1_pct'] = {
            key: 100 * (value - baseline[key]) / baseline[key]
            if value is not None and baseline[key] else None
            for key, value in metrics.items()
        }
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('intervals', type=Path, nargs=3, metavar='FILE')
    args = parser.parse_args()
    try:
        result = compare(args.intervals)
    except (ValueError, OSError):
        parser.error('expected three distinct, complete pad-gpu files with matching frequency tables')
    print(json.dumps(result, indent=2, allow_nan=False))
