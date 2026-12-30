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
# Reduced from upstream #1117. No identifiers, app names or wake schedules.
SLEEP = ("2026-12-30 02:52:06 +0800 Sleep   \tEntering Sleep state due to "
         "'Software Sleep pid=-1':TCPKeepAlive=active Using Batt (Charge:87%) 12 secs\n")
WAKE = ('2026-12-30 02:52:18 +0800 Wake   \tWake from Invalid [CDNVA] : '
        'due to piano.usb/UserActivity Assertion Using BATT (Charge:87%)\n')
DETAIL = '2026-12-30 02:52:18 +0800 WakeDetails   \tDriverReason:piano.usb - DriverDetails:\n'


class SleepWakes(unittest.TestCase):
    def read(self, data, code=0, *, file=False, pmset=False):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'PRIVATE.log'
            if file:
                path.write_text(data)
            flags = ['--pmset'] if pmset else []
            run = subprocess.run([sys.executable, SCRIPT, *flags, path if file else '-'],
                                 input='' if file else data, text=True, capture_output=True)
        self.assertEqual(run.returncode, code, run.stderr)
        for marker in ('PRIVATE', '12345', '2026-12-30', '02:52:', '87%'):
            self.assertNotIn(marker, run.stderr + run.stdout)
        if code:
            self.assertEqual(run.stdout, '')
        else:
            return json.loads(run.stdout)

    def test_pmset_usb_wake_ignores_assertions_requests_and_waketime(self):
        log = ('2026-12-30 02:52:01 +0800 Assertions PRIVATE IOPMrootDomain:piano.usb\n'
               + SLEEP + '2026-12-30 02:52:07 +0800 Wake Requests [PRIVATE request=SleepService]\n'
               '2026-12-30 02:52:07 +0800 PM Client Acks Delays to Sleep notifications: PRIVATE\n'
               + WAKE + DETAIL +
               '2026-12-30 02:52:18 +0800 Kernel Client Acks Sm8750Wifi driver is slow (293 ms)\n'
               '2026-12-30 02:52:18 +0800 WakeTime WakeTime: 6148914691.228 sec\n')
        self.assertEqual(self.read(log, pmset=True, file=True), {
            'source': 'pmset', 'pairs': 1, 'wake_reasons': {'usb': 1},
            'sleep_seconds_by_wake_reason': {'usb': dict(shortest=12, longest=12, total=12)}})
        self.read(log, 2)
        self.read(ROW, 2, pmset=True)

    def test_pmset_midnight_offset_change_and_multiple_reasons(self):
        midnight = (SLEEP.replace('02:52:06', '23:59:59').replace('12 secs', '1 sec') +
                    WAKE.replace('30 02:52:18 +0800', '31 01:00:00 +0900').replace('87%)\n', '87%) 30 secs\n'))
        other = (SLEEP + WAKE + DETAIL).replace('usb', 'keyboard').replace('02:', '03:')
        log = (SLEEP + WAKE + other + midnight).replace('\n', '\r\n')
        report = self.read(log, pmset=True)
        self.assertEqual(report['wake_reasons'], {'usb': 2, 'keyboard': 1})
        self.assertEqual(report['sleep_seconds_by_wake_reason']['usb'], dict(shortest=1, longest=12, total=13))

    def test_pmset_refuses_partial_conflicting_or_interrupted_pairs(self):
        pair = SLEEP + WAKE
        for invalid in (SLEEP, WAKE, DETAIL, SLEEP + DETAIL + WAKE, pair + SLEEP, pair + WAKE,
                        SLEEP + SLEEP + WAKE, pair + pair, pair + DETAIL + DETAIL,
                        pair + DETAIL.replace('usb', 'keyboard'), pair + DETAIL.replace(':18', ':19'),
                        pair + DETAIL.replace(' +0800', ''), pair.replace('12 secs', '13 secs'),
                        pair.replace('12 secs', ''), pair.replace('02:52', '24:52'),
                        pair.replace('+0800', '+2500'), pair.replace('piano.usb', 'piano.usbx'),
                        pair.replace('piano.usb', 'piano.cancelled'), pair.replace('piano.usb', 'piano.aborted'),
                        pair.replace('piano.usb', 'PRIVATE'), pair.replace('Wake   ', 'DarkWake   '),
                        SLEEP + '2026-12-30 02:52:07 +0800 Start PRIVATE\n' + WAKE):
            with self.subTest(invalid=invalid):
                self.read(invalid, 2, pmset=True)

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
