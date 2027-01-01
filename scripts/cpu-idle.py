#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare two machdep.sm8750_cpuidle snapshots from one boot of an OPD2409."""
import argparse
import json
from pathlib import Path
import re


# v1.0.0 k27 0061 sm8750_cpuidle_format. Only entries are cumulative
# counts. Subtracting the rounded residency percentages would be misleading.
HEADER = re.compile(
    r'level ([0-3]) of ([0-3]), (OS-initiated|platform-coordinated) mode(, ret as power-down)?, '
    r'latency limit (?P<limit>[0-9]+) us(?:, boot irq period (?P<period>[1-9][0-9]*) us)?; '
    r'psci version (0x[0-9a-f]+|0), CPU_SUSPEND features (-?[0-9]+)')
STATE = re.compile(r'state (wfi|ret|cl5|ss3) entries ([0-9]+) residency [0-9]+\.[0-9]%')
ROW = re.compile(
    r'cpu([0-7]) (.+) \(denied ([0-9]+), rejected ([0-9]+), last error -?[0-9]+'
    r'(, ret off)?(, cl5 off)?(, ss3 off)?(?:, ([0-9]+) through the reset vector)?\)')
STATES = ('wfi', 'ret', 'cl5', 'ss3')


def parse(path):
    lines = path.read_text(encoding='ascii').splitlines()
    header = HEADER.fullmatch(lines[0]) if lines else None
    if not header or header[1] > header[2] or len(lines) < 9:
        raise ValueError
    # No pending period is printed as an absent field. UINT32_MAX is the internal sentinel.
    if int(header['limit']) >= 2**32 or int(header['period'] or 0) >= 2**32 - 1:
        raise ValueError
    cpus = []
    for cpu, line in enumerate(lines[1:9]):
        row = ROW.fullmatch(line)
        if not row or int(row[1]) != cpu:
            raise ValueError
        counts = {}
        for field in row[2].split(', '):
            state = STATE.fullmatch(field)
            if not state or state[1] in counts:
                raise ValueError
            counts[state[1]] = int(state[2])
        if tuple(counts) != STATES[:len(counts)] or len(counts) <= max(1, int(header[2])):
            raise ValueError
        counts.update(denied=int(row[3]), rejected=int(row[4]), reset_resumes=int(row[8] or 0))
        if max(counts.values()) >= 2**64:
            raise ValueError
        disabled = {name for i, name in enumerate(STATES[1:], 5) if row[i]}
        cpus.append((counts, disabled))
    if any(line.startswith(('cpu', 'level ')) for line in lines[9:]):
        raise ValueError
    return header, cpus


def compare(before, after):
    a, first = parse(before)
    b, second = parse(after)
    # Mode, configured maximum and firmware capabilities should be stable.
    if a.groups()[1:4] != b.groups()[1:4] or a.groups()[-2:] != b.groups()[-2:]:
        raise ValueError
    rows = []
    for cpu, ((old, off), (new, now_off)) in enumerate(zip(first, second)):
        if not off <= now_off or not old.keys() <= new.keys():
            raise ValueError
        delta = {key: new[key] - value for key, value in old.items()}
        if min(delta.values()) < 0:
            raise ValueError
        # The kernel may first expose ss3 after a suspend. No prior sample.
        rows.append(dict(cpu=cpu, entries={k: delta.get(k) for k in STATES},
                         denied=delta['denied'], rejected=delta['rejected'],
                         reset_resumes=delta['reset_resumes'], disabled=sorted(now_off),
                         newly_disabled=sorted(now_off - off)))
    return dict(mode=a[3], max_level=int(a[2]), levels=[int(a[1]), int(b[1])],
                latency_limits_us=[int(h['limit']) for h in (a, b)],
                boot_irq_periods_us=[int(h['period']) if h['period'] else None for h in (a, b)],
                cpus=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    args = parser.parse_args()
    try:
        result = compare(args.before, args.after)
    except (ValueError, OSError):
        parser.error('need complete, ordered CPU counters with consistent configuration from one boot')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
