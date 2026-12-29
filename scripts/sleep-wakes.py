#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Summarize completed SM8750 sleep cycles from one boot's existing text log."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

# XNU v1.0.0, arm64-drain-IPCC-doorbell-in-s2idle-without-waking-and-count.
# The level counters are for the boot CPU at the selected ceiling only.
MARK = b'sm8750-sleep: suspend '
START = re.compile(rb'([0-9]{1,10}): CPUs down to (?:wfi|ret|cl5|ss3), wake on\b')
DETACH = re.compile(rb'Sm8750Dwc3: USB-C detach [0-9]{1,10} \(UCSI\)(?:: .*|$)')
OVERRIDE = b'Sm8750Dwc3: USB-C port in use or not known (UCSI): VBUS/session override set'
WAKE = re.compile(
    rb'([0-9]{1,10}): woke after ([0-9]{1,17})\.([0-9]{3}) s by '
    rb'(power-key|lid|usb|volume-down|timer|keyboard|interrupt ([0-9]{1,10})); '
    rb'([0-9]{1,20}) polls, ([0-9]{1,20}) IPIs, ([0-9]{1,20}) spurious, ([0-9]{1,20}) ipcc; '
    rb'(wfi|ret|cl5|ss3) \+([0-9]{1,20}) \(denied \+([0-9]{1,20}), rejected \+([0-9]{1,20})\)')


def summarize(lines):
    previous = completed = gaps = 0
    reasons, irqs, activity = Counter(), Counter(), Counter()
    levels = {}
    durations = {}
    usb_context = Counter()
    notice = at_start = 'unknown'
    armed = None
    for line in lines:
        _, marker, tail = line.partition(MARK)
        if not marker:
            if DETACH.search(line.rstrip()):
                notice = 'detach'
            elif OVERRIDE in line:
                notice = 'override_set'
            continue
        if b'woke after' not in tail:
            # Save the last device-mode notice only at a matching suspend
            # boundary. A cancelled attempt must not label the next one.
            start = START.match(tail)
            armed = int(start[1]) if start else None
            at_start, notice = notice, 'unknown'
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
        armed = None
        notice = 'unknown'
        reasons[key] += 1
        span = durations.setdefault(key, dict(shortest=ms, longest=ms, total=0))
        span['shortest'] = min(span['shortest'], ms)
        span['longest'] = max(span['longest'], ms)
        span['total'] += ms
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
    parser.add_argument('log', help='text file or - for stdin')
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
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
