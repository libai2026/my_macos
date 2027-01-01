#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Summarize SM8750 kernel wake records or complete pmset sleep/wake pairs."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
import sys

# XNU v1.0.0, arm64-drain-IPCC-doorbell-in-s2idle-without-waking-and-count.
# The level counters are for the boot CPU at the selected ceiling only.
MARK = b'sm8750-sleep: suspend '
START = re.compile(rb'([0-9]{1,10}): CPUs down to (?:wfi|ret|cl5|ss3), wake on\b')
LLCC = re.compile(rb'([0-9]{1,10}): LLCC ISLAND1 read at the entry: ')
ENTRY = re.compile(rb'([0-9]{1,10})(?:: SoCCP | entry: RPMh sleep | entry smem: )')
DETACH = re.compile(rb'Sm8750Dwc3: USB-C detach [0-9]{1,10} \(UCSI\)(?:: .*|$)')
OVERRIDE = b'Sm8750Dwc3: USB-C port in use or not known (UCSI): VBUS/session override set'
WAKE = re.compile(
    rb'([0-9]{1,10}): woke after ([0-9]{1,17})\.([0-9]{3}) s by '
    rb'(power-key|lid|usb|volume-down|timer|keyboard|interrupt ([0-9]{1,10})); '
    rb'([0-9]{1,20}) polls, ([0-9]{1,20}) IPIs, ([0-9]{1,20}) spurious, ([0-9]{1,20}) ipcc; '
    rb'(wfi|ret|cl5|ss3) \+([0-9]{1,20}) \(denied \+([0-9]{1,20}), rejected \+([0-9]{1,20})\)')


def record_span(durations, key, duration):
    span = durations.setdefault(key, dict(shortest=duration, longest=duration, total=0))
    span['shortest'] = min(span['shortest'], duration)
    span['longest'] = max(span['longest'], duration)
    span['total'] += duration


# pmset -g log (upstream #1117). The duration belongs to Sleep. WakeTime
# and the trailing duration on Wake measure different things.
PM_EVENT = re.compile(
    rb'^(\d{4}-\S+ \S+(?: \S+)?)\s+'
    rb'(Sleep|Wake\s+Requests|Wake|WakeDetails|DarkWake|Start|Shutdown|Restart)\b\s*(.*)$')
PM_STAMP = re.compile(rb'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d{4}')
PM_SLEEP = re.compile(rb"Entering Sleep state due to '[^']+':.*\s([0-9]{1,10}) secs?")
PM_WAKE = re.compile(rb'Wake from [^:]+:\s+due to piano\.(power-key|lid|usb|volume-down|timer|keyboard|irq)/\S+.*')
PM_DETAILS = re.compile(rb'DriverReason:\s*piano\.([a-z-]+)\s+- DriverDetails:.*')


def summarize_pmset(lines):
    reasons, durations = Counter(), {}
    start = wake = reason = None
    detailed = False
    for line in lines:
        event = PM_EVENT.fullmatch(line.rstrip())
        if not event:
            continue
        stamp, kind, body = event.groups()
        if kind.endswith(b'Requests'):
            continue
        if not PM_STAMP.fullmatch(stamp):
            raise ValueError('missing or invalid pmset timestamp')
        try:
            when = datetime.strptime(stamp.decode('ascii'), '%Y-%m-%d %H:%M:%S %z')
        except ValueError:
            raise ValueError('invalid pmset date or UTC offset') from None
        if kind == b'Sleep':
            match = PM_SLEEP.fullmatch(body)
            if not match or start is not None or (wake is not None and when < wake):
                raise ValueError('invalid or overlapping pmset sleep')
            start, seconds = when, int(match[1])
            detailed = False
        elif kind == b'Wake':
            match = PM_WAKE.fullmatch(body)
            if not match or start is None or (when - start).total_seconds() != seconds:
                raise ValueError('unpaired pmset wake, unknown reason or inconsistent sleep duration')
            reason = match[1].decode('ascii')
            reasons[reason] += 1
            record_span(durations, reason, seconds)
            start, wake = None, when
        elif kind == b'WakeDetails':
            match = PM_DETAILS.fullmatch(body)
            if (not match or start is not None or when != wake or detailed
                    or match[1].decode('ascii') != reason):
                raise ValueError('unmatched or conflicting pmset wake details')
            detailed = True
        else:
            raise ValueError('select direct pmset sleep/wake pairs from one boot')
    if start is not None or not reasons:
        raise ValueError('expected complete pmset sleep/wake pairs')
    return dict(source='pmset', pairs=sum(reasons.values()), wake_reasons=reasons,
                sleep_seconds_by_wake_reason=durations)


def summarize(lines):
    previous = completed = gaps = 0
    reasons, irqs, activity = Counter(), Counter(), Counter()
    levels = {}
    durations = {}
    usb_context = Counter()
    notice = at_start = 'unknown'
    preparing = armed = None
    for line in lines:
        _, marker, tail = line.partition(MARK)
        if not marker:
            if DETACH.search(line.rstrip()):
                notice = 'detach'
            elif OVERRIDE in line:
                notice = 'override_set'
            continue
        if b'woke after' not in tail:
            # The kernel prints LLCC before the CPU line, then SoCCP,
            # RPMh and possibly several SMEM lines before parking.
            llcc = LLCC.match(tail)
            if llcc and armed is None and preparing is None:
                preparing = int(llcc[1])
                continue
            entry = ENTRY.match(tail)
            if entry and int(entry[1]) == armed:
                continue
            start = START.match(tail)
            armed = int(start[1]) if start else None
            at_start = notice if armed is not None and preparing in (None, armed) else 'unknown'
            preparing = None
            notice = 'unknown'
            continue
        match = WAKE.fullmatch(tail.rstrip())
        if not match:
            raise ValueError('incomplete or unknown wake summary')
        seq, seconds, fraction, reason, irq, polls, ipis, spurious, ipcc, level, entries, denied, rejected = match.groups()
        seq = int(seq)
        if not previous < seq < 2**32:
            raise ValueError('use ordered, non-overlapping wake records from one boot')
        if previous:
            gaps += seq - previous - 1
        previous = seq
        ms = int(seconds) * 1000 + int(fraction)
        polls, ipis, spurious, ipcc = map(int, (polls, ipis, spurious, ipcc))
        entries, denied, rejected = map(int, (entries, denied, rejected))
        if int(irq or 0) >= 2**32 or max(ms, polls, ipis, spurious, ipcc, entries, denied, rejected) >= 2**64:
            raise ValueError('wake counter out of range')
        completed += 1
        if irq is not None:
            irqs[int(irq)] += 1
            reason = b'irq'
        key = reason.decode('ascii')
        if key == 'usb':
            usb_context[at_start if armed == seq else 'unknown'] += 1
        preparing = armed = None
        notice = 'unknown'
        reasons[key] += 1
        record_span(durations, key, ms)
        activity.update(polls=polls, ipis=ipis, spurious=spurious, ipcc=ipcc)
        group = levels.setdefault(level.decode('ascii'), Counter())
        group.update(cycles=1, sleep_ms=ms, entries=entries, denied=denied, rejected=rejected,
                     cycles_without_entry=int(entries == 0))
    if not completed:
        raise ValueError('no completed SM8750 wake summaries')
    return dict(completed=completed, sequence_gaps=gaps, wake_reasons=reasons, wake_irqs=irqs,
                usb_wakes_by_pre_sleep_notice=usb_context,
                sleep_ms_by_wake_reason=durations, sleep_activity=activity, by_level_limit=levels)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pmset', action='store_true', help='read direct piano.* wakes in pmset -g log (seconds)')
    parser.add_argument('log', help='text file or - for stdin')
    args = parser.parse_args()
    analyze = summarize_pmset if args.pmset else summarize
    try:
        if args.log == '-':
            result = analyze(sys.stdin.buffer)
        else:
            with Path(args.log).open('rb') as stream:
                result = analyze(stream)
    except OSError:
        parser.error('cannot read the log')
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
