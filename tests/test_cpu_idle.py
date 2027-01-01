# SPDX-License-Identifier: GPL-2.0-only
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/cpu-idle.py'


def snapshot(n):
    header = ('level 2 of 2, OS-initiated mode, latency limit 4294967295 us; '
              'psci version 0x10001, CPU_SUSPEND features 1')
    rows = [f'cpu{i} state wfi entries {2**53 + n} residency 0.0%, state ret entries {i*n} '
            f'residency 10.0%, state cl5 entries 0 residency 0.0% '
            f'(denied {n}, rejected 0, last error 0)' for i in range(8)]
    return '\n'.join([header, *rows, 'rpmh PRIVATE', ''])


class Idle(unittest.TestCase):
    def run_pair(self, a, b, code=0):
        with tempfile.TemporaryDirectory() as folder:
            pair = [Path(folder) / name for name in ('PRIVATE1', 'PRIVATE2')]
            for path, text in zip(pair, (a, b)):
                path.write_text(text)
            run = subprocess.run([sys.executable, SCRIPT, *pair], text=True, capture_output=True)
        self.assertEqual(run.returncode, code, run.stderr)
        self.assertNotIn('PRIVATE', run.stdout + run.stderr)
        if code:
            self.assertEqual(run.stdout, '')
        else:
            return json.loads(run.stdout)

    def test_counts_and_new_disable_are_distinct(self):
        a = snapshot(0).replace('error 0)', 'error -2, cl5 off)', 1)
        b = snapshot(1).replace('error 0)', 'error -2, cl5 off)', 1)
        b = b.replace('rejected 0, last error 0)', 'rejected 1, last error -2, ret off, 2 through the reset vector)', 1)
        b = b.replace('level 2', 'level 1').replace('4294967295', '130')
        report = self.run_pair(a, b)
        self.assertEqual(report['levels'], [2, 1])
        self.assertEqual(report['latency_limits_us'], [4294967295, 130])
        cpus = report['cpus']
        self.assertEqual(cpus[0]['newly_disabled'], [])
        self.assertEqual(cpus[1]['newly_disabled'], ['ret'])
        self.assertEqual((cpus[1]['rejected'], cpus[1]['reset_resumes']), (1, 2))
        self.assertEqual(cpus[7]['entries'], dict(wfi=1, ret=7, cl5=0, ss3=None))
        self.assertEqual(cpus[7]['denied'], 1)

    def test_periodic_irq_is_independent_of_exit_latency(self):
        def active(n, us):
            return snapshot(n).replace(' us;', f' us, boot irq period {us} us;')

        start = active(3, 8333).replace('4294967295', '44')
        report = self.run_pair(start, active(4, 6944))
        self.assertEqual(report['boot_irq_periods_us'], [8333, 6944])
        self.assertEqual(report['latency_limits_us'], [44, 4294967295])
        self.assertEqual(report['cpus'][6]['entries']['ret'], 6)
        self.assertEqual(self.run_pair(snapshot(2), start)['boot_irq_periods_us'], [None, 8333])
        self.assertEqual(self.run_pair(start, snapshot(4))['boot_irq_periods_us'], [8333, None])
        self.assertEqual(self.run_pair(snapshot(1), snapshot(2))['boot_irq_periods_us'], [None, None])
        self.run_pair(start, active(4, 8333).replace('0x10001', '0x10002'), 2)

    def test_reject_invalid_irq_period_or_latency(self):
        for suffix in ('0', '4294967295', '4294967296', '-1', '8333 us, boot irq period 6944'):
            with self.subTest(suffix=suffix):
                self.run_pair(snapshot(1), snapshot(2).replace(' us;', f' us, boot irq period {suffix} us;'), 2)
        self.run_pair(snapshot(1), snapshot(2).replace('4294967295', '4294967296'), 2)

    def test_sleep_state_newly_visible_is_not_zero(self):
        def ss3(n):
            return snapshot(n).replace(' (denied', f', state ss3 entries {n} residency 0.0% (denied')
        self.assertIsNone(self.run_pair(snapshot(1), ss3(2))['cpus'][0]['entries']['ss3'])
        self.assertEqual(self.run_pair(ss3(1), ss3(3))['cpus'][0]['entries']['ss3'], 2)
        self.run_pair(ss3(1), snapshot(3), 2)

    def test_reject_partial_mixed_or_decreasing_data(self):
        for old, new in [('cpu7', 'cpu6'), ('cpu1', 'PRIVATE'), ('ret entries', 'wfi entries'),
                         ('OS-initiated', 'platform-coordinated'), ('denied 3', 'denied 0'),
                         ('cl5 entries 0', 'cl5 entries 18446744073709551616')]:
            with self.subTest(field=old):
                self.run_pair(snapshot(2), snapshot(3).replace(old, new, 1), 2)
        self.run_pair(snapshot(1), snapshot(2) + snapshot(2), 2)
        self.run_pair(snapshot(2), snapshot(1), 2)
        self.run_pair(snapshot(1).replace('error 0)', 'error -2, ret off)'), snapshot(2), 2)


if __name__ == '__main__':
    unittest.main()
