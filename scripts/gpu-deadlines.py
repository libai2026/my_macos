#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Summarize an existing erhai-bench GPU trace without enabling tracing."""
import argparse
import json
from pathlib import Path
from statistics import median
import struct

# v1.0.0 drivers/soc/frametrace/FrameTrace.h and Sm8750Gpu.cpp.
HEADER = struct.Struct('<8I2Q')
ENTRY = struct.Struct('<Q4I')
MAX_SLOTS = 32768
GPU_FREQ, GPU_FRAME = 3, 7
VOTE = 1 << 16
HIGH_MHZ = 967  # Same comparison as pad-gpu and upstream issue #929.


def group(margins):
    # The driver independently truncates both intervals to microseconds.
    # A tie at this precision does not establish which happened first.
    return dict(frames=len(margins), early=sum(x > 0 for x in margins),
                late=sum(x < 0 for x in margins), equal_us=margins.count(0),
                median_margin_us=median(margins) if margins else None)


def summarize(stream):
    header = stream.read(HEADER.size)
    if len(header) != HEADER.size:
        raise ValueError('incomplete header')
    magic, version, width, capacity, on, numer, denom, _, written, now = HEADER.unpack(header)
    if (magic != 0x31525445 or version != 2 or width != ENTRY.size or
            not 0 < capacity <= MAX_SLOTS or capacity & (capacity - 1) or
            not numer or not denom or on):
        raise ValueError('expected a stopped v2 GPU trace with a valid timebase')
    data = stream.read(capacity * width + 1)
    if len(data) != capacity * width:
        raise ValueError('unexpected trace size')
    low, high, times = [], [], []
    votes = high_votes = 0
    # Before wrap the unused tail is not part of the capture. After wrap all
    # slots are valid. None of the aggregates depend on physical slot order.
    for i in range(min(written, capacity)):
        tick, kind, mhz, work, budget = ENTRY.unpack_from(data, i * width)
        if not 0 < tick <= now or not 1 <= kind <= GPU_FRAME:
            raise ValueError('invalid timestamp or non-GPU event')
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
    if not times:
        raise ValueError('no GPU frame events in the retained trace')
    span = (max(times) - min(times)) * numer / denom / 1e6
    return dict(overwritten_events=max(0, written - capacity), frame_event_span_ms=round(span, 3),
                votes=votes, votes_ge_967_mhz=high_votes,
                lt_967_mhz=group(low), ge_967_mhz=group(high))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path, help='existing stopped v2 *.gpu.bin file')
    args = parser.parse_args()
    try:
        with args.trace.open('rb') as stream:
            result = summarize(stream)
    except OSError:
        parser.error('cannot read trace file')
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
