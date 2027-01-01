# SPDX-License-Identifier: GPL-2.0-only
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/screen-off.py'
OFF = '21:42:33  pmset   Display is turned off (PRIVATE)'
WAKE = '21:42:45.737 kernel (Sm8750Gpu) gpu wake after 3760 ms asleep (#1)'
SLEEP = '21:43:06.773 kernel (Sm8750Gpu) gpu idle -> slumber after 4000 ms quiet (#4, entry 1723 us)'
END = '21:43:08.932 PRIVATE'
ON = '21:43:10 pmset Display is turned on'


class ScreenOff(unittest.TestCase):
    def sample(self, *lines, error=False):
        with tempfile.TemporaryDirectory() as root:
            log = Path(root) / 'PRIVATE.log'
            log.write_text('\n'.join(lines), encoding='utf-8')
            run = subprocess.run([sys.executable, SCRIPT, log], text=True, capture_output=True)
        self.assertNotIn('PRIVATE', run.stdout + run.stderr)
        self.assertEqual(run.returncode, 2 if error else 0, run.stderr)
        if error:
            self.assertEqual(run.stdout, '')
        else:
            return json.loads(run.stdout)

    def test_last_record_is_only_an_observation(self):
        self.assertEqual(self.sample(OFF, WAKE, SLEEP, END), dict(
            end='last_record', observed_ms=35932, gpu_slumbers=1, gpu_wakes=1,
            last_gpu_event='slumber', last_gpu_event_to_end_ms=2159, gpu_idle_reports=[]))

    def test_later_wake_replaces_slumber(self):
        got = self.sample(OFF, SLEEP, WAKE.replace('21:42:45.737', '21:43:09.001'), ON)
        self.assertEqual((got['end'], got['last_gpu_event'], got['last_gpu_event_to_end_ms']),
                         ('display_on', 'wake', 999))

    def test_midnight_requires_dates_and_ignores_quoted_messages(self):
        got = self.sample('2026-12-29 23:59:59.990 pmset Display is turned off',
                          '2026-12-30 00:00:00.001 PRIVATE ' + SLEEP)
        self.assertEqual(got['observed_ms'], 11)
        self.assertIsNone(got['last_gpu_event'])
        self.assertIsNone(got['last_gpu_event_to_end_ms'])

    def test_summary_only_exposes_unlogged_gpu_activity(self):
        # The first report can span the display-off boundary.
        got = self.sample(OFF, '21:42:36 kernel (Sm8750Gpu) gpu idle last 61 s: '
                               'slumbers 3, wakes 2, longest wake 12.007 ms', ON)
        self.assertEqual(got['gpu_idle_reports'], [dict(at_ms=3000, window_s=61, slumbers=3,
                                                        wakes=2, longest_wake_us=12007)])
        self.assertEqual((got['gpu_slumbers'], got['gpu_wakes']), (0, 0))
        self.assertIsNone(got['last_gpu_event'])
        self.assertIsNone(got['last_gpu_event_to_end_ms'])

    def test_summary_does_not_duplicate_events_or_replace_last_transition(self):
        got = self.sample(OFF, WAKE, SLEEP,
                          '21:43:06.773 kernel (Sm8750Gpu) gpu idle last 60 s: '
                          'slumbers 1, wakes 1, longest wake 0.008 ms',
                          '21:44:07 kernel (Sm8750Gpu) gpu idle last 60 s: '
                          'slumbers 1, wakes 0, longest wake 0.000 ms',
                          '21:44:08 PRIVATE kernel (Sm8750Gpu) gpu idle last 1 s')
        self.assertEqual((got['gpu_slumbers'], got['gpu_wakes']), (1, 1))
        self.assertEqual((got['last_gpu_event'], got['last_gpu_event_to_end_ms']), ('slumber', 61227))
        self.assertEqual(got['gpu_idle_reports'], [
            dict(at_ms=33773, window_s=60, slumbers=1, wakes=1, longest_wake_us=8),
            dict(at_ms=94000, window_s=60, slumbers=1, wakes=0, longest_wake_us=None)])

    def test_driver_logs_only_one_of_four_later_wakes(self):
        header = SCRIPT.parents[1] / 'upstream/drivers/soc/gpu/Sm8750Gpu/adreno830'
        with tempfile.TemporaryDirectory() as tmp:
            writer = Path(tmp) / 'selected'
            subprocess.run(['c++', '-std=c++17', '-I', header, '-x', 'c++', '-', '-o', writer],
                           input=r"""
#include "A830Idle.h"
#include <cstdio>
int main() {
    for (unsigned n = 9; n <= 12; ++n)
        if (A830IdleLogged(n))
            std::printf("21:43:%02u kernel (Sm8750Gpu) gpu wake after 200 ms asleep (#%u)\n", n, n);
}
""", text=True, check=True)
            lines = subprocess.check_output([writer], text=True).splitlines()
        got = self.sample(OFF, *lines, '21:43:40 kernel (Sm8750Gpu) gpu idle last 60 s: '
                          'slumbers 4, wakes 4, longest wake 2.415 ms')
        self.assertEqual(got['gpu_wakes'], 1)
        self.assertEqual(got['gpu_idle_reports'][0]['wakes'], 4)
        self.assertEqual(got['last_gpu_event_to_end_ms'], 30000)

    def test_reject_invalid_summary_without_partial_output(self):
        report = '21:43:07 kernel (Sm8750Gpu) gpu idle last 60 s: slumbers 1, wakes 1, longest wake 0.001 ms'
        self.sample(OFF, report, report, error=True)
        for bad in ('59 s: slumbers 1, wakes 1, longest wake 1.000 ms',
                    '18446744074 s: slumbers 1, wakes 1, longest wake 1.000 ms', '60 s: slumbers 1, wakes 0, longest wake 0.001 ms',
                    '60 s: slumbers 0, wakes 0, longest wake 0.000 ms',
                    '60 s: slumbers 4294967296, wakes 1, longest wake 1.234 ms',
                    '60 s: slumbers 1, wakes 1, longest wake 4294967.296 ms',
                    '60 s: slumbers 1, wakes 1, longest wake 1.2 ms',
                    '60 s: slumbers 1, wakes 1, longest wake 0.000 ms PRIVATE'):
            with self.subTest(bad=bad):
                self.sample(OFF, WAKE, report.split('60 s')[0] + bad, error=True)

    def test_reject_ambiguous_or_mixed_sessions(self):
        for lines in [(OFF,), (WAKE, END), (OFF, OFF, END), (OFF, WAKE, WAKE), (OFF, SLEEP, WAKE), (OFF, ON, ON),
                      (OFF, '00:00:01 PRIVATE'), (OFF, '25:00:01 PRIVATE'), (OFF, '2026-12-29 ' + END),
                      (OFF, '21:43:09 kern.boottime PRIVATE'), (OFF, SLEEP.split('4000')[0]),
                      (OFF, '21:43:09 pmset Display is turned o'), (OFF, 'PRIVATE')]:
            with self.subTest(lines=lines):
                self.sample(*lines, error=True)


if __name__ == '__main__':
    unittest.main()
