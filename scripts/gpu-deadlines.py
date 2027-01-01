#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Summarize an existing erhai-bench GPU or panel trace without enabling tracing."""
import argparse
import json
from pathlib import Path
from statistics import median
import struct

# v1.0.1 drivers/soc/frametrace/FrameTrace.h, A830Dcvs.cpp and NativeGopDisplay.cpp.
HEADER = struct.Struct('<8I2Q')
ENTRY = struct.Struct('<Q4I')
MAX_SLOTS = 32768
GPU_FREQ, GPU_FRAME = 3, 7
SWAP_SUBMIT, SHOWN, UNFINISHED = 16, 21, 25
NEW_FRAME, POINTER = 2, 4
VOTE = 1 << 16
HIGH_MHZ = 967  # Same comparison as pad-gpu and upstream issue #929.


def group(margins):
    # The driver independently truncates both intervals to microseconds.
    # A tie at this precision does not establish which happened first.
    return dict(frames=len(margins), early=sum(x > 0 for x in margins),
                late=sum(x < 0 for x in margins), equal_us=margins.count(0),
                median_margin_us=median(margins) if margins else None)


def display_intervals(shown, numer, denom):
    if not shown:
        raise ValueError('no presentation events in the retained trace')
    # Slot reservation precedes timestamping. Sort by tick and reject ambiguous boundaries.
    shown.sort()
    frames = combined = pointer_only = other = 0
    with_pointer, without_pointer = [], []
    last = previous_frame = None
    standalone = False
    for tick, flags in shown:
        if tick == last or flags & ~7:
            raise ValueError('ambiguous presentation timestamp or flags')
        last = tick
        if flags & NEW_FRAME:
            frames += 1
            combined += bool(flags & POINTER)
            if previous_frame is not None:
                intervals = with_pointer if standalone else without_pointer
                intervals.append((tick - previous_frame) * numer / denom / 1e6)
            previous_frame = tick
            standalone = False
        elif flags & POINTER:
            pointer_only += 1
            standalone = True
        else:
            other += 1

    def stats(values):
        return dict(intervals=len(values), median_ms=median(values) if values else None,
                    max_ms=max(values, default=None))

    return dict(shown_events=len(shown), frames=frames, combined=combined,
                pointer_only=pointer_only, other_shown=other,
                with_pointer_only=stats(with_pointer), without_pointer_only=stats(without_pointer))


def summarize(stream, *, display=False):
    header = stream.read(HEADER.size)
    if len(header) != HEADER.size:
        raise ValueError('incomplete header')
    magic, version, width, capacity, on, numer, denom, _, written, now = HEADER.unpack(header)
    if (magic != 0x31525445 or version != 2 or width != ENTRY.size or
            not 0 < capacity <= MAX_SLOTS or capacity & (capacity - 1) or
            not numer or not denom or on):
        raise ValueError('expected a stopped v2 trace with a valid timebase')
    data = stream.read(capacity * width + 1)
    if len(data) != capacity * width:
        raise ValueError('unexpected trace size')
    low, high, times = [], [], []
    votes = high_votes = 0
    shown = []
    kinds = range(SWAP_SUBMIT, UNFINISHED + 1) if display else range(1, GPU_FRAME + 1)
    # The unused tail before the first wrap is outside the capture.
    for i in range(min(written, capacity)):
        tick, kind, a, b, c = ENTRY.unpack_from(data, i * width)
        if not 0 < tick <= now or kind not in kinds:
            raise ValueError('invalid timestamp or unexpected trace event')
        if display:
            if kind == SHOWN:
                shown.append((tick, b))
            continue
        mhz, work, budget = a, b, c
        if kind == GPU_FRAME:
            if not mhz:
                raise ValueError('invalid frame frequency')
            times.append(tick)
            (high if mhz >= HIGH_MHZ else low).append(budget - work)
        elif kind == GPU_FREQ and budget & VOTE:
            # For kind 3 the third payload word contains flags. Periodic
            # status samples are not successful changes in the GMU target.
            votes += 1
            high_votes += mhz >= HIGH_MHZ
    if display:
        return dict(overwritten_events=max(0, written - capacity), **display_intervals(shown, numer, denom))
    if not times:
        raise ValueError('no GPU frame events in the retained trace')
    span = (max(times) - min(times)) * numer / denom / 1e6
    return dict(overwritten_events=max(0, written - capacity), frame_event_span_ms=round(span, 3),
                votes=votes, votes_ge_967_mhz=high_votes,
                lt_967_mhz=group(low), ge_967_mhz=group(high))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--display', action='store_true', help='analyze panel presentations instead of GPU deadlines')
    parser.add_argument('trace', type=Path, help='stopped v2 *.gpu.bin or, with --display, *.disp.bin')
    args = parser.parse_args()
    try:
        with args.trace.open('rb') as stream:
            result = summarize(stream, display=args.display)
    except OSError:
        parser.error('cannot read trace file')
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
