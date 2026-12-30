#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare two Sm8750Thermal ioreg plists from the same boot, in acquisition order."""
import argparse
import json
from pathlib import Path
import plistlib
import struct
from xml.parsers.expat import ExpatError


def uint(value, bits=64):
    if type(value) is not int or not 0 <= value < 1 << bits:
        raise ValueError
    return value


def read(path):
    services = plistlib.loads(path.read_bytes())
    if not isinstance(services, list) or len(services) != 1 or not isinstance(services[0], dict):
        raise ValueError
    data = services[0]
    # Critical polls skip the normal per-cluster update. Do not use stale properties.
    if uint(data['thermal-state']) >= 3 or type(data['low-power-mode']) is not bool:
        raise ValueError
    return data


def delta(first, last):
    return uint(uint(last) - uint(first))


def cluster(before, after, prefix):
    def pair(key):
        return before[prefix + key], after[prefix + key]

    table, current = pair('levels-khz')
    limits = [uint(v, 32) for v in pair('rate-limit-us')]
    if (not isinstance(table, bytes) or table != current or not 0 < len(table) <= 32 * 4
            or len(table) % 4 or not limits[0] or limits[0] != limits[1]
            or any(uint(v, 32) for v in pair('scmi-status'))):
        raise ValueError
    levels = struct.unpack(f'<{len(table) // 4}I', table)
    if not levels[0] or tuple(sorted(levels)) != levels:
        raise ValueError
    old, new = pair('residency-ms')
    if any(not isinstance(row, list) or len(row) != len(levels) for row in (old, new)):
        raise ValueError
    # SCMI orders levels by kHz. Different level indices may share a frequency.
    by_freq = {}
    for khz, a, b in zip(levels, old, new):
        by_freq[khz] = by_freq.get(khz, 0) + delta(a, b)
    total = sum(by_freq.values())
    if not total:
        raise ValueError
    return dict(sampled_ms=total, min_khz=levels[0],
                min_pct=round(100 * by_freq[levels[0]] / total, 2),
                residency_ms_by_khz=by_freq, rate_limit_us=limits[0],
                level_changes=delta(*pair('level-changes')), csw_updates=delta(*pair('csw-updates')))


def compare(before, after):
    if before['low-power-mode'] != after['low-power-mode']:
        raise ValueError
    return dict(low_power_mode=after['low-power-mode'],
                input_boosts=delta(before['cpu-input-boosts'], after['cpu-input-boosts']),
                perf=cluster(before, after, 'cpu0-'), prime=cluster(before, after, 'cpu1-'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    args = parser.parse_args()
    try:
        result = compare(read(args.before), read(args.after))
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException, ExpatError, OverflowError, TypeError):
        parser.error('need two complete, comparable CPU residency samples from one boot')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
