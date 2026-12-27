# SPDX-License-Identifier: GPL-2.0-only
"""Run the ten-second GPU comparison against synthetic driver counters."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/pad-gpu'
FIRST = 'busy_us 3500000 low_busy_us 400 submits 123 bursts 3 low_submits 4 ms_at_mhz 0:300 342:2000 967:900 1100:600'
LAST = 'busy_us 6063000 low_busy_us 500 submits 750 bursts 7 low_submits 6 ms_at_mhz 0:1300 342:3000 967:5900 1100:3600'


class GpuSample(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.command('uname', 'echo Darwin')
        self.command('sysctl', '''[ "$*" = "-n machdep.sm8750_gpu_busy" ] || exit 1
echo read >> calls
echo PRIVATE >&2
if [ -e waited ]; then cat last; else cat first; fi''')
        self.command('sleep', '''echo wait "$*" >> calls
case "$*" in
    5) [ ! -e waited ] ;;
    10) [ ! -e waited ] && touch waited ;;
    *) exit 1 ;;
esac''')

    def command(self, name, body):
        path = self.root / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)

    def sample(self, last=LAST, first=FIRST, code=0, args=()):
        (self.root / 'calls').unlink(missing_ok=True)
        (self.root / 'waited').unlink(missing_ok=True)
        (self.root / 'first').write_text(first)
        (self.root / 'last').write_text(last)
        run = subprocess.run([SCRIPT, *args], cwd=self.root, text=True, capture_output=True,
                             env={'PATH': f'{self.root}:/usr/bin:/bin'})
        self.assertEqual(run.returncode, code, run.stderr + run.stdout)
        self.assertNotIn('PRIVATE', run.stdout + run.stderr)
        if code:
            self.assertEqual(run.stdout, '')
        return dict(line.split('=') for line in run.stdout.splitlines())

    def test_interval_separates_busy_time_sleep_and_votes(self):
        self.assertEqual(self.sample(), dict(
            gpu_accounted_ms='10000', gpu_busy_pct='25.63', gpu_asleep_pct='10.00',
            gpu_submits='627', gpu_awake_vote_mhz='941.89', gpu_vote_342_mhz_ms='1000',
            gpu_vote_967_mhz_ms='5000', gpu_vote_1100_mhz_ms='3000'))

    def test_idle_waits_before_both_samples_without_polling(self):
        standard = self.sample()
        self.assertEqual((self.root / 'calls').read_text().splitlines(), ['read', 'wait 10', 'read'])
        self.assertEqual(self.sample(args=('--idle',)), standard)
        self.assertEqual((self.root / 'calls').read_text().splitlines(), ['wait 5', 'read', 'wait 10', 'read'])
        self.command('uname', 'echo Linux')
        self.sample(args=('--idle',), code=2)
        self.assertFalse((self.root / 'calls').exists())

    def test_all_asleep_has_no_active_average(self):
        got = self.sample(FIRST.replace('0:300 ', '0:10300 '))
        self.assertEqual(got['gpu_asleep_pct'], '100.00')
        self.assertEqual(got['gpu_awake_vote_mhz'], 'unknown')
        self.assertEqual(got['gpu_busy_pct'], '0.00')

    def test_reset_missing_level_changed_table_and_bad_data(self):
        for last in (FIRST, 'none', LAST.replace('750', '0'), LAST.replace('3600', '1'),
                     LAST.replace('967:', '960:'), LAST.replace('967:', '342:'),
                     LAST.replace('6063000', '16063000'), LAST.rsplit(' ', 1)[0],
                     LAST.replace('low_submits', 'PRIVATE'), LAST + '\nPRIVATE',
                     LAST.replace('5900', 'PRIVATE'), LAST.replace('5900', '-1')):
            with self.subTest(last=last):
                self.sample(last, code=2)

    def test_no_sample_or_wrong_platform_never_waits(self):
        self.sample(first='none', code=2)
        self.assertFalse((self.root / 'waited').exists())
        self.sample(args=('--write',), code=2)
        self.command('uname', 'echo Linux')
        self.sample(code=2)
        self.assertFalse((self.root / 'waited').exists())


if __name__ == '__main__':
    unittest.main()
