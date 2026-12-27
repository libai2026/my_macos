# SPDX-License-Identifier: GPL-2.0-only
"""Only synthetic registry snapshots. Use Apple's plutil on a macOS runner."""
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/pad-thermal'


class Thermal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.command('uname', 'echo Darwin')
        self.command('ioreg', '''[ "$1 $2 $3 $5 $6" = "-a -r -c -d 1" ] || exit 1
cat "$4.plist"''')
        self.command('sysctl', '''[ "$*" = "-n machdep.sm8750_sleep" ] || exit 1
echo "on; state 3; suspends 22 (aborted 0), last 123 ms by usb, total 1234 ms; wakes: power-key 0 lid 1 usb 21 timer 0; PRIVATE"''')
        if sys.platform != 'darwin':
            plutil = self.root / 'plutil'
            plutil.write_text(f'#!{sys.executable} -S\n' + '''
import plistlib, sys
_, extract, path, fmt, expect, kind, output, dest, stdin = sys.argv
assert (extract, fmt, expect, output, dest, stdin) == ('-extract', 'raw', '-expect', '-o', '-', '-')
obj = plistlib.loads(sys.stdin.buffer.read())
for key in path.split('.'):
    obj = obj[int(key) if isinstance(obj, list) else key]
if type(obj) is not {'bool': bool, 'integer': int}[kind]:
    sys.exit(1)
print(str(obj).lower())
''')
            plutil.chmod(0o755)

    def command(self, name, body):
        path = self.root / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)

    def service(self, name, fields):
        raw = plistlib.dumps([dict(fields, Serial='PRIVATE')])
        (self.root / (name + '.plist')).write_bytes(raw)

    def sample(self, *args, code=0):
        result = subprocess.run([SCRIPT, *args], cwd=self.root, text=True, capture_output=True,
                                env={'PATH': f'{self.root}:/usr/bin:/bin'})
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertNotIn('PRIVATE', result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines())

    def test_power_and_temperature_units_and_wake_counters(self):
        self.service('Sm8750Thermal', {
            'hottest-cpu-deci-c': 980, 'gpu-temp-deci-c': 802, 'skin-mC': 55000,
            'xo-mC': 42650, 'thermal-state': 0, 'low-power-mode': False,
            'cpu0-current-khz': 900000, 'cpu1-current-khz': 4320000,
            'cpu0-ceiling-khz': 2400000, 'cpu1-ceiling-khz': 4320000})
        self.service('Sm8750Policy', {'sm8750-policy-lpm': 0, 'sm8750-policy-gpu-khz': 0})
        self.service('AppleSmartBattery', {
            'Temperature': 3500, 'IsCharging': False, 'AppleRawExternalConnected': True,
            'ExternalConnected': False, 'BatteryData': {'Temperature': 1000},
            'PowerTelemetryData': {'SystemLoad': 18800, 'SystemPowerIn': 5000}})
        self.assertEqual(self.sample(), dict(
            cpu_c='98.00', gpu_c='80.20', skin_c='55.00', xo_c='42.65', thermal_state='0',
            thermal_lpm='0', cpu0_mhz='900.000', cpu1_mhz='4320.000',
            cpu0_ceiling_mhz='2400.000', cpu1_ceiling_mhz='4320.000', policy_lpm='0',
            gpu_policy_limit_mhz='0.000', battery_c='35.00', system_w='18.800',
            external='1', charging='0', suspends='22', usb_wakes='21', lpm_agreement='off'))

    def test_missing_fields_and_disagreement(self):
        self.service('Sm8750Thermal', {
            'skin-mC': 2**32 - 1250, 'xo-mC': -500, 'low-power-mode': False,
            'gpu-temp-deci-c': 'PRIVATE', 'hottest-cpu-deci-c': '123'})
        self.service('Sm8750Policy', {'sm8750-policy-lpm': 1, 'sm8750-policy-gpu-khz': 342000})
        self.command('sysctl', 'echo "suspends 0 (aborted 0); wakes: usb PRIVATE; usb 42"')
        got = self.sample()
        self.assertEqual(got['skin_c'], '-1.25')
        self.assertEqual(got['xo_c'], '-0.50')
        self.assertEqual(got['gpu_policy_limit_mhz'], '342.000')
        self.assertEqual(got['lpm_agreement'], 'mismatch')
        self.assertEqual(got['suspends'], '0')
        for key in ('battery_c', 'system_w', 'charging', 'cpu_c', 'gpu_c', 'usb_wakes'):
            self.assertEqual(got[key], 'unknown')

    def test_lpm_on_and_zero_counts(self):
        self.service('Sm8750Thermal', {'low-power-mode': True, 'skin-mC': 31000})
        self.service('Sm8750Policy', {'sm8750-policy-lpm': 1})
        self.command('sysctl', 'echo "on; suspends 0 (aborted 0); wakes: usb 0"')
        got = self.sample()
        self.assertEqual(got['lpm_agreement'], 'on')
        self.assertEqual(got['usb_wakes'], '0')

    def test_no_thermal_driver_is_inconclusive(self):
        self.service('AppleSmartBattery', {'Temperature': 3050})
        self.command('sysctl', 'echo PRIVATE >&2; exit 1')
        got = self.sample(code=2)
        for key in ('skin_c', 'thermal_state', 'lpm_agreement', 'suspends', 'usb_wakes'):
            self.assertEqual(got[key], 'unknown')

    def test_wrong_platform_or_argument(self):
        self.assertEqual(self.sample('--write', code=2), {})
        self.command('uname', 'echo Linux')
        self.assertEqual(self.sample(code=2), {})


if __name__ == '__main__':
    unittest.main()
