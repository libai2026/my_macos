#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Summarize completed Sm8750VideoVT sessions from an existing plain-text log."""
import argparse
import json
from pathlib import Path
import re
import sys

# v1.0.0 Sm8750VideoVTHost.cpp, end of worker(). Live fallback messages
# are suppressed for repeated reasons, so counting them would under-report.
MARK = b'Sm8750VideoVT: copy stats '
# Only accept complete v1.0.0 labels from VTHost and zeroCopyPlan.
REASONS = frozenset(b"""none dbuf-unavailable lock slot-busy slots-full memory format crop-origin
geometry alloc-offset-unaligned plane-0-not-on-4KiB stride uv-offset short partial-last-frame""".split())
STATS = re.compile(
    rb'session ([0-9]{1,10}) frames ([0-9]{1,20}) total-us ([0-9]{1,20}) max-us ([0-9]{1,20}) '
    rb'irqs ([0-9]{1,20}) wakeups ([0-9]{1,20}) zc-frames ([0-9]{1,20}) '
    rb'zc-refused ([0-9]{1,20}) last-refusal (?P<reason>[a-zA-Z0-9-]+)')


def summarize(lines):
    sessions = set()
    copies = micros = peak = direct = refused = partial = 0
    for line in lines:
        _, marker, tail = line.partition(MARK)
        if not marker:
            continue
        match = STATS.fullmatch(tail.rstrip())
        if not match or match.group('reason') not in REASONS:
            raise ValueError('incomplete or unrecognized copy statistics')
        *fields, reason = match.groups()
        sid, frames, total, maximum, irqs, wakes, zc, rejects = map(int, fields)
        if sid >= 2**32 or max(frames, total, maximum, irqs, wakes, zc, rejects) >= 2**64:
            raise ValueError('counter out of range')
        if sid in sessions:
            raise ValueError('repeated session identifier; use one non-overlapping log per boot')
        if not maximum <= total <= frames * maximum or (rejects == 0) != (reason == b'none'):
            raise ValueError('inconsistent copy statistics')
        sessions.add(sid)
        copies += frames
        micros += total
        peak = max(peak, maximum)
        direct += zc
        refused += rejects
        partial += reason == b'partial-last-frame'
    if not sessions:
        raise ValueError('no completed Sm8750VideoVT session summaries')
    return dict(session_summaries=len(sessions), copied_frames=copies, zero_copy_frames=direct,
                zero_copy_refusals=refused, sessions_last_refusal_partial=partial,
                copy_total_us=micros, copy_max_us=peak if copies else None,
                copy_mean_us=round(micros / copies, 2) if copies else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', help='single-boot log file or - for stdin')
    args = parser.parse_args()
    try:
        if args.log == '-':
            result = summarize(sys.stdin.buffer)
        else:
            with Path(args.log).open('rb') as stream:
                result = summarize(stream)
    except OSError:
        parser.error('cannot read the log')
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result))


if __name__ == '__main__':
    main()
