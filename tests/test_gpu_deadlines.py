# SPDX-License-Identifier: GPL-2.0-only
"""Offline GPU deadline summaries for the v2 Erhai trace ABI."""
from io import BytesIO
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/gpu-deadlines.py'
summarize = runpy.run_path(str(SCRIPT))['summarize']


def trace(*events, capacity=8, written=None):
    # Use the producer's little-endian layout, including zeroed tail slots.
    header = struct.pack('<8IQQ', 0x31525445, 2, 24, capacity, 0, 125, 3, 0,
                         len(events) if written is None else written, 2400000)
    slots = b''.join(struct.pack('<QIIII', *event) for event in events)
    return header + slots.ljust(capacity * 24, b'\0')


EARLY = (24000, 7, 967, 4000, 4500)
LATE = (48000, 7, 900, 5000, 4500)


class Deadlines(unittest.TestCase):
    def test_separate_frame_margins_from_vote_and_status_events(self):
        report = summarize(BytesIO(trace(
            EARLY, LATE, (72000, 7, 1100, 300, 300), (96000, 7, 1050, 301, 300),
            (99000, 3, 967, 0, 0x1040b), (100000, 3, 1100, 250, 0x040c),
            (101000, 3, 525, 0, 0x10306), (102000, 1, 50, 42, 0))))
        self.assertEqual(report, dict(
            overwritten_events=0, frame_event_span_ms=3.0, votes=2, votes_ge_967_mhz=1,
            lt_967_mhz=dict(frames=1, early=0, late=1, equal_us=0, median_margin_us=-500),
            ge_967_mhz=dict(frames=3, early=1, late=1, equal_us=1, median_margin_us=0)))

    def test_wrap_uses_retained_slots_and_timestamp_extremes(self):
        data = trace(LATE, (72000, 7, 607, 10, 11), EARLY, (36000, 2, 8, 7, 1),
                     capacity=4, written=10)
        report = summarize(BytesIO(data))
        self.assertEqual(report['overwritten_events'], 6)
        self.assertEqual(report['frame_event_span_ms'], 2)
        self.assertEqual(report['lt_967_mhz']['median_margin_us'], -249.5)
        self.assertEqual(report['ge_967_mhz']['frames'], 1)

    def test_unused_tail_and_absent_group(self):
        report = summarize(BytesIO(trace(EARLY, LATE, written=1)))
        self.assertEqual(report['frame_event_span_ms'], 0)
        self.assertEqual(report['lt_967_mhz']['frames'], 0)
        self.assertIsNone(report['lt_967_mhz']['median_margin_us'])

    def test_reject_bad_header_running_trace_and_incomplete_slots(self):
        data = trace(EARLY)
        for index, value in [(0, 0), (1, 1), (2, 23), (3, 0), (3, 3), (3, 65536),
                             (4, 1), (5, 0), (6, 0)]:
            bad = bytearray(data)
            struct.pack_into('<I', bad, 4 * index, value)
            with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                summarize(BytesIO(bad))
        for bad in (data[:47], data[:-1], data + b'x', trace(), trace(EARLY, written=2),
                    trace((1, 1, 0, 0, 0)), trace((1, 7, 0, 2, 3)),
                    trace((2400001, 7, 967, 2, 3)), trace(EARLY, (2, 21, 0, 0, 0))):
            with self.assertRaises(ValueError):
                summarize(BytesIO(bad))

    def test_display_counts_pointer_only_and_combined_without_inflating_frames(self):
        # 24,000 ticks per ms. The pointer-only events outside complete intervals are still counted.
        data = trace((12000, 21, 10, 5, 0), (24000, 21, 11, 3, 0),
                     (48000, 21, 12, 5, 0), (72000, 21, 13, 4, 0),
                     (96000, 21, 14, 7, 0), (120000, 24, 3, 1000, 3),
                     (144000, 21, 15, 2, 0), (150000, 21, 16, 5, 0))
        report = summarize(BytesIO(data), display=True)
        self.assertEqual((report['shown_events'], report['frames'], report['combined'],
                          report['pointer_only'], report['other_shown']), (7, 3, 1, 4, 0))
        self.assertEqual(report['with_pointer_only'], dict(intervals=1, median_ms=3, max_ms=3))
        self.assertEqual(report['without_pointer_only'], dict(intervals=1, median_ms=2, max_ms=2))

    def test_display_wrap_sorts_ticks_and_uses_integer_differences(self):
        t = 2**60
        data = bytearray(trace((t+72000, 21, 2, 3, 0), (t+96000, 21, 3, 6, 0),
                               (t, 21, 1, 2, 0), (t+1, 21, 1, 5, 0),
                               capacity=4, written=6))
        struct.pack_into('<Q', data, 40, t+96000)
        report = summarize(BytesIO(data), display=True)
        self.assertEqual(report['overwritten_events'], 2)
        self.assertEqual(report['with_pointer_only']['median_ms'], 3)
        self.assertEqual(report['without_pointer_only']['median_ms'], 1)
        self.assertEqual(report['combined'], 1)

    def test_display_without_frame_pair_and_malformed_traces(self):
        pointer = (24000, 21, 42, 5, 0)
        for data in (trace(pointer), trace(pointer, (48000, 21, 4, 1, 0))):
            report = summarize(BytesIO(data), display=True)
            self.assertEqual(report['frames'], 0)
            for key in ('with_pointer_only', 'without_pointer_only'):
                self.assertEqual(report[key], dict(intervals=0, median_ms=None, max_ms=None))
        self.assertEqual(report['other_shown'], 1)
        for data in (trace(EARLY), trace(pointer, EARLY), trace(pointer, pointer), trace((1, 21, 1, 8, 0)),
                     trace((2, 24, 1, 2, 3)), trace(pointer)[:-1], trace(pointer, written=2)):
            with self.assertRaises(ValueError):
                summarize(BytesIO(data), display=True)

    def test_display_cli_reads_stopped_trace_without_revealing_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'PRIVATE.disp.bin'
            for data, code in ((trace((12000, 21, 1, 3, 0)), 0), (trace(LATE), 2)):
                path.write_bytes(data)
                run = subprocess.run([sys.executable, SCRIPT, '--display', path], text=True, capture_output=True)
                self.assertEqual(run.returncode, code)
                self.assertNotIn('PRIVATE', run.stdout + run.stderr)
                if code:
                    self.assertEqual(run.stdout, '')
                else:
                    self.assertEqual(json.loads(run.stdout)['frames'], 1)
                self.assertEqual(path.read_bytes(), data)

    def test_display_matches_pinned_bench_frame_and_pointer_counts(self):
        # Mirror test_pointer_moves_are_no_frames with the upstream producer layout and analyzer.
        source = r"""
#include "FrameTraceAnalyze.h"
int main(void) {
    ErhaiTraceHeader h = {
        .magic=ERHAI_TRACE_MAGIC, .version=ERHAI_TRACE_VERSION,
        .entryBytes=sizeof(ErhaiTraceEntry), .capacity=32,
        .numer=125, .denom=3, .next=24, .now=4800000
    };
    ErhaiTraceEntry slots[32] = {0};
    for (unsigned i=0; i<h.next; ++i)
        slots[i] = (ErhaiTraceEntry){(i+1)*200000, kErhaiTraceShown, i+1, i%2 ? 5 : 7, 200000};
    ErhaiTraceSummary s;
    if (erhaiTraceAnalyzeEntries(NULL, 0, 0, slots, h.next, 0, h.numer, h.denom, 120, &s)) return 1;
    erhaiPrintTraceSummaryJson(stderr, &s);
    return fwrite(&h, sizeof h, 1, stdout)!=1 || fwrite(slots, sizeof slots, 1, stdout)!=1;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            writer = Path(tmp) / 'panel'
            subprocess.run(['cc', '-std=c11', '-I', ROOT / 'upstream/userland/bench', '-x', 'c', '-', '-o', writer],
                           input=source, text=True, check=True)
            output = subprocess.run([writer], capture_output=True, check=True)
        bench = json.loads(output.stderr)
        got = summarize(BytesIO(output.stdout), display=True)
        self.assertEqual(got['frames'], bench['shown_frames'])
        self.assertEqual(got['combined'] + got['pointer_only'], bench['pointer_updates'])
        self.assertEqual(got['with_pointer_only']['intervals'], 11)
        self.assertAlmostEqual(got['with_pointer_only']['median_ms'], bench['frame_ms']['p50'], places=3)
        self.assertEqual(got['without_pointer_only']['intervals'], 0)

    def test_pinned_driver_header_produces_compatible_records(self):
        # Produce bytes with the actual upstream ABI, independently of Python's struct layout.
        source = r"""
#include <stdio.h>
#include "FrameTrace.h"
int main(void) {
    const ErhaiTraceHeader header = {
        .magic=ERHAI_TRACE_MAGIC, .version=ERHAI_TRACE_VERSION,
        .entryBytes=sizeof(ErhaiTraceEntry), .capacity=2,
        .numer=125, .denom=3, .next=2, .now=72000
    };
    const ErhaiTraceEntry entries[] = {
        {.t=24000, .kind=kErhaiTraceGpuFreq, .a=967, .c=1u<<16},
        {.t=48000, .kind=kErhaiTraceGpuFrame, .a=967, .b=4100, .c=4000}
    };
    return fwrite(&header, sizeof header, 1, stdout)!=1 ||
           fwrite(entries, sizeof entries, 1, stdout)!=1;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            writer = Path(tmp) / 'writer'
            includes = ROOT / 'upstream/drivers/soc/frametrace'
            subprocess.run(['cc', '-std=c11', '-I', includes, '-x', 'c', '-', '-o', writer],
                           input=source, text=True, check=True)
            result = summarize(BytesIO(subprocess.check_output([writer])))
        self.assertEqual(result['votes_ge_967_mhz'], 1)
        self.assertEqual(result['ge_967_mhz']['median_margin_us'], -100)

    def test_cli_uses_file_only_and_never_prints_raw_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'PRIVATE.gpu.bin'
            for data, expected in [(trace(EARLY), 0), (b'PRIVATE', 2), (None, 2)]:
                if data is None:
                    path.unlink()
                else:
                    path.write_bytes(data)
                run = subprocess.run([sys.executable, SCRIPT, path], text=True, capture_output=True)
                self.assertEqual(run.returncode, expected)
                self.assertNotIn('PRIVATE', run.stdout + run.stderr)
                if expected:
                    self.assertEqual(run.stdout, '')
                else:
                    self.assertEqual(json.loads(run.stdout)['ge_967_mhz']['early'], 1)
                    self.assertEqual(path.read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
