# SPDX-License-Identifier: GPL-2.0-only
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/sleep-wakes.py'
ROW = ('PRIVATE kernel: sm8750-sleep: suspend 12345: woke after 2.009 s by usb; '
       '7 polls, 6 IPIs, 5 spurious, 4 ipcc; ss3 +0 (denied +3, rejected +1)\n')


class SleepWakes(unittest.TestCase):
    def read(self, data, code=0, *, file=False):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'PRIVATE.log'
            if file:
                path.write_text(data)
            run = subprocess.run([sys.executable, SCRIPT, path if file else '-'],
                                 input='' if file else data, text=True, capture_output=True)
        self.assertEqual(run.returncode, code, run.stderr)
        for marker in ('PRIVATE', '12345'):
            self.assertNotIn(marker, run.stderr + run.stdout)
        if code:
            self.assertEqual(run.stdout, '')
        else:
            return json.loads(run.stdout)

    def test_activity_does_not_count_as_a_wake(self):
        skipped = 'sm8750-sleep: suspend 12346 cancelled before the park by PRIVATE\n'
        irq = ROW.replace('usb', 'interrupt 274').replace('ss3 +0', 'cl5 +9').replace('2.009', '0.000')
        report = self.read(ROW + skipped + irq.replace('12345', '12347') + irq.replace('12345', '12348'), file=True)
        self.assertEqual((report['completed'], report['sequence_gaps']), (3, 1))
        self.assertEqual(report['wake_reasons'], {'usb': 1, 'irq': 2})
        self.assertEqual(report['wake_irqs'], {'274': 2})
        self.assertEqual(report['sleep_activity'], dict(polls=21, ipis=18, spurious=15, ipcc=12))
        self.assertEqual(report['by_level_limit']['ss3'], dict(cycles=1, sleep_ms=2009, entries=0, denied=3,
                                                               rejected=1, cycles_without_entry=1))
        self.assertEqual(report['by_level_limit']['cl5']['entries'], 18)
        self.assertEqual(report['by_level_limit']['cl5']['cycles_without_entry'], 0)

    def test_short_and_overnight_sleep_grouped_by_final_reason(self):
        def row(seq, seconds, reason):
            return ROW.replace('12345', str(seq)).replace('2.009', seconds).replace('usb', reason)

        data = (row(1, '1.160', 'keyboard') + row(2, '0.000', 'timer') +
                row(4, '26039.351', 'keyboard') + row(5, '5.320', 'keyboard') +
                row(6, '0.014', 'interrupt 274') + row(7, '0.002', 'interrupt 275'))
        report = self.read(data)
        self.assertEqual(report['sequence_gaps'], 1)
        self.assertEqual(report['wake_reasons'], {'keyboard': 3, 'timer': 1, 'irq': 2})
        self.assertEqual(report['sleep_ms_by_wake_reason'], {
            'keyboard': dict(shortest=1160, longest=26039351, total=26045831),
            'timer': dict(shortest=0, longest=0, total=0),
            'irq': dict(shortest=2, longest=14, total=16),
        })
        self.assertEqual(report['wake_irqs'], {'274': 1, '275': 1})

    def test_usb_notices_are_bound_to_one_matching_suspend(self):
        detach = 'PRIVATE Sm8750Dwc3: USB-C detach 2 (UCSI)\n'
        active = ('Sm8750Dwc3: USB-C port in use or not known (UCSI): '
                  'VBUS/session override set\n')
        start = 'sm8750-sleep: suspend 12345: CPUs down to ss3, wake on power-key cover-open usb, poll 250 ms\n'
        wake = ROW.replace('2.009', '10.793')
        report = self.read(detach + start + wake)
        self.assertEqual(report['usb_wakes_by_pre_sleep_notice'], {'detach': 1})
        self.assertEqual(report['sleep_ms_by_wake_reason']['usb']['total'], 10793)
        traces = (detach + active + start + wake, detach + start + active + wake, detach + wake,
                  detach + start.replace('12345', '99') + wake, detach + start + start + wake,
                  detach + 'sm8750-sleep: suspend 12345 cancelled by lid\n' + start + wake,
                  start + wake.replace('usb', 'lid'))
        data = ''.join(trace.replace('12345', str(i)) for i, trace in enumerate(traces, 1))
        result = self.read(data, file=True)
        self.assertEqual(result['usb_wakes_by_pre_sleep_notice'],
                         {'detach': 1, 'override_set': 1, 'unknown': 4})
        self.assertEqual(result['wake_reasons'], {'usb': 6, 'lid': 1})

    def test_usb_notice_survives_entry_diagnostics_for_the_same_cycle(self):
        detach = 'Sm8750Dwc3: USB-C detach 7 (UCSI)\n'
        prefix = 'PRIVATE sm8750-sleep: suspend 12345'
        llcc = prefix + ': LLCC ISLAND1 read at the entry: reserved ways 0\n'
        start = prefix + ': CPUs down to ss3, wake on power-key cover-open usb, poll 250 ms\n'
        gate = prefix + ': SoCCP D3 (TCSR 0x3): votes withdrawn\n'
        rpmh = prefix + ' entry: RPMh sleep PRIVATE\n'
        smem = prefix + ' entry smem: PRIVATE\n'
        for before, during in [('', gate), (llcc, ''), ('', rpmh), ('', smem),
                               (llcc, gate + rpmh + smem + smem)]:
            result = self.read(detach + before + start + during + ROW)
            self.assertEqual(result['usb_wakes_by_pre_sleep_notice'], {'detach': 1})
        for before, during in [(llcc.replace('12345', '9'), ''), ('', gate.replace('12345', '9')),
                               ('', rpmh.replace('12345', '9')), ('', smem.replace('12345', '9')),
                               ('', prefix + ' aborted: CPUs 0x4 did not park\n'), ('', llcc),
                               ('', prefix + ' cancelled during the park by lid\n')]:
            result = self.read(detach + before + start + during + ROW)
            self.assertEqual(result['usb_wakes_by_pre_sleep_notice'], {'unknown': 1})

    def test_named_sources_and_integer_precision(self):
        for reason in ('power-key', 'lid', 'volume-down', 'timer', 'keyboard'):
            text = ROW.replace('usb', reason).replace('2.009', '9007199254740.993').replace('ss3', 'ret')
            report = self.read(text.replace('\n', '\r\n'))
            self.assertEqual(report['wake_reasons'], {reason: 1})
            self.assertEqual(report['by_level_limit']['ret']['sleep_ms'], 2**53 + 1)
            self.assertEqual(report['sleep_ms_by_wake_reason'][reason]['total'], 2**53 + 1)

    def test_refuse_partial_mixed_or_ambiguous_data(self):
        self.read('PRIVATE sm8750-sleep: suspend 7: CPUs down to ss3\n', 2)
        self.read(ROW + ROW, 2)
        other = ROW.replace('12345', '12346')
        for old, new in [('12346', '1'), ('12346', str(2**32)), ('usb', 'PRIVATE'),
                         ('usb', 'interrupt 4294967296'), ('2.009', '18446744073709551.616'),
                         ('7 polls', f'{2**64} polls'), ('ss3', 'PRIVATE'), (', rejected +1)', '')]:
            with self.subTest(field=old):
                self.read(ROW + other.replace(old, new), 2)


if __name__ == '__main__':
    unittest.main()
