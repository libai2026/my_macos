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
            last_gpu_event='slumber', last_gpu_event_to_end_ms=2159))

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

    def test_reject_ambiguous_or_mixed_sessions(self):
        for lines in [(OFF,), (WAKE, END), (OFF, OFF, END), (OFF, WAKE, WAKE), (OFF, SLEEP, WAKE), (OFF, ON, ON),
                      (OFF, '00:00:01 PRIVATE'), (OFF, '25:00:01 PRIVATE'), (OFF, '2026-12-29 ' + END),
                      (OFF, '21:43:09 kern.boottime PRIVATE'), (OFF, SLEEP.split('4000')[0]),
                      (OFF, '21:43:09 pmset Display is turned o'), (OFF, 'PRIVATE')]:
            with self.subTest(lines=lines):
                self.sample(*lines, error=True)


if __name__ == '__main__':
    unittest.main()
