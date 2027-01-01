#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Measure one screen-off interval in a time-ordered excerpt like upstream #657."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys

STAMP = re.compile(r'((?:[0-9]{4}-[0-9]{2}-[0-9]{2} )?[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?)\s+(.+)')
DISPLAY = re.compile(r'pmset\s+Display is turned (on|off)(?:\s.*)?')
GPU = 'kernel (Sm8750Gpu) gpu '
REPORT = re.compile(r'idle last ([0-9]{1,11}) s: slumbers ([0-9]{1,10}), wakes ([0-9]{1,10}), '
                    r'longest wake ([0-9]{1,7})\.([0-9]{3}) ms')


def elapsed_ms(start, end):
    delta = end - start
    return (delta.days * 86400 + delta.seconds) * 1000 + delta.microseconds // 1000


def idle_report(detail, offset):
    # reportSlumbers emits nonempty windows after >= 60 s, in whole seconds.
    match = REPORT.fullmatch(detail)
    if not match:
        raise ValueError
    seconds, slumbers, wakes, whole, fraction = map(int, match.groups())
    longest = whole * 1000 + fraction
    if (not 60 <= seconds <= (2**64 - 1) // 1_000_000_000 or
            max(slumbers, wakes, longest) >= 2**32 or not (slumbers or wakes) or
            (not wakes and longest)):
        raise ValueError
    return dict(at_ms=offset, window_s=seconds, slumbers=slumbers, wakes=wakes,
                longest_wake_us=longest if wakes else None)


def summarize(lines):
    start = last = transition = event = None
    closed = False
    dated = None
    wakes = slumbers = 0
    reports = []
    last_report = None
    for line in lines:
        if not line.strip():
            continue
        match = STAMP.fullmatch(line.strip())
        if not match or closed:
            raise ValueError
        stamp, message = match.groups()
        has_date = ' ' in stamp
        now = datetime.fromisoformat(stamp if has_date else '2000-01-01 ' + stamp)
        if last is not None and (dated != has_date or now < last):
            raise ValueError
        dated, last = has_date, now
        display = DISPLAY.fullmatch(message)
        if display and display[1] == 'off':
            if start is not None:
                raise ValueError
            start = now
        elif start is None or message.startswith('kern.boottime'):
            raise ValueError
        elif display:
            closed = True
        elif message.startswith(GPU):
            detail = message[len(GPU):]
            # Reject a repeated transition at the same timestamp. The excerpt
            # might contain an overlap between two copies of the same log.
            if now == transition and detail.startswith(('idle ->', 'wake ')):
                raise ValueError
            if re.match(r'idle -> slumber after [0-9]+ ms quiet\b', detail):
                event, transition = 'slumber', now
                slumbers += 1
            elif re.match(r'wake after [0-9]+ ms asleep\b', detail):
                event, transition = 'wake', now
                wakes += 1
            elif detail.startswith('idle last'):
                # Windows include transitions also logged separately and can begin before display off.
                if now == last_report:
                    raise ValueError
                reports.append(idle_report(detail, elapsed_ms(start, now)))
                last_report = now
            elif detail.startswith(('idle ->', 'wake ')):
                raise ValueError
        elif re.match(r'pmset\s+Display is turned', message):
            raise ValueError
    if not start or last == start:
        raise ValueError
    return dict(end='display_on' if closed else 'last_record', observed_ms=elapsed_ms(start, last),
                gpu_slumbers=slumbers, gpu_wakes=wakes, gpu_idle_reports=reports, last_gpu_event=event,
                last_gpu_event_to_end_ms=elapsed_ms(transition, last) if transition else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('excerpt', type=Path)
    args = parser.parse_args()
    try:
        with args.excerpt.open(encoding='utf-8') as lines:
            result = summarize(lines)
    except (OSError, ValueError):
        print('Expected one ordered excerpt from display off to display on or the last record.', file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
