# SPDX-License-Identifier: GPL-2.0-only
"""Run the offline decoder summary against synthetic session counters."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/video-copy.py'
ROW = ('PRIVATE kernel (Sm8750Video) Sm8750VideoVT: copy stats session 7812345 frames 12 '
       'total-us 5032 max-us 554 irqs 58 wakeups 44 zc-frames 0 zc-refused 12 '
       'last-refusal partial-last-frame\n')


class VideoCopy(unittest.TestCase):
    def read(self, text, code=0, *, file=False):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'PRIVATE.log'
            if file:
                path.write_text(text)
            run = subprocess.run([sys.executable, SCRIPT, path if file else '-'],
                                 input='' if file else text, text=True, capture_output=True)
        self.assertEqual(run.returncode, code, run.stderr)
        self.assertNotIn('PRIVATE', run.stdout + run.stderr)
        self.assertNotIn('7812345', run.stdout + run.stderr)
        if code:
            self.assertEqual(run.stdout, '')
        else:
            return json.loads(run.stdout)

    def test_mixed_sessions_weight_by_copies_and_ignore_live_events(self):
        other = ('Sm8750VideoVT: copy stats session 2 frames 1 total-us 1000 max-us 1000 '
                 'irqs 20 wakeups 30 zc-frames 40 zc-refused 3 last-refusal slot-busy\r\n')
        live = 'Sm8750VideoVT: zerocopy copy-fallback partial-last-frame session 2 PRIVATE\n'
        self.assertEqual(self.read(live + ROW + other, file=True), dict(
            session_summaries=2, copied_frames=13, zero_copy_frames=40, zero_copy_refusals=15,
            sessions_last_refusal_partial=1, copy_total_us=6032, copy_max_us=1000, copy_mean_us=464.0))

    def test_no_copies_has_no_time_sample(self):
        zero = ('Sm8750VideoVT: copy stats session 1 frames 0 total-us 0 max-us 0 '
                'irqs 3 wakeups 2 zc-frames 20 zc-refused 0 last-refusal none')
        result = self.read(zero)
        self.assertIsNone(result['copy_mean_us'])
        self.assertIsNone(result['copy_max_us'])
        self.assertEqual(result['zero_copy_frames'], 20)

    def test_missing_truncated_or_duplicate_never_returns_partial_results(self):
        for text in ('PRIVATE', ROW + ROW, ROW + 'Sm8750VideoVT: copy stats session 2 frames <private>'):
            with self.subTest(length=len(text)):
                self.read(text, 2)

    def test_bad_counters_and_opaque_reasons(self):
        for old, new in (('7812345', str(2**32)), ('irqs 58', 'irqs ' + str(2**64)),
                         ('max-us 554', 'max-us 100'), ('5032', '123'), ('frames 12', 'frames -1'),
                         ('partial-last-frame', 'none')):
            with self.subTest(field=old):
                self.read(ROW.replace(old, new), 2)
        for label in ('PRIVATE', 'partial-last-fram'):
            self.read(ROW.replace('partial-last-frame', label), 2)
        result = self.read(ROW.replace('partial-last-frame', 'plane-0-not-on-4KiB'))
        self.assertEqual(result['sessions_last_refusal_partial'], 0)


if __name__ == '__main__':
    unittest.main()
