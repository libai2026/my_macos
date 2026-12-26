# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the tablet script with synthetic command output, never a device."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

STATUS = Path(__file__).resolve().parents[1] / 'scripts/pad-status'


class Status(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.command('uname', 'echo Darwin')
        self.command('sw_vers', 'if [ "$1" = -productVersion ]; then echo 27.3.1; else echo 26C91; fi')
        self.command('sysctl', 'if [ "$2" = hw.ncpu ]; then echo 8; else echo 12345678900; fi')
        self.command('pmset', 'echo "InternalBattery-0 (id=PRIVATE) 87%; charging"')
        self.command('ioreg', '''echo '"serial-number" = <"PRIVATE">'
echo '"system-firmware-version" = <"onepluspad-2pro-macos 0.16.0 (99d7077fe9ae)">' ''')

    def command(self, name, body):
        path = self.root / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)

    def status(self, *args):
        return subprocess.run([STATUS, *args], text=True, capture_output=True,
                              env={'PATH': f'{self.root}:/usr/bin:/bin'})

    def test_known_and_wrong_revision(self):
        run = self.status('--expect', '99d7077fe9ae')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(dict(line.split('=') for line in run.stdout.splitlines()), dict(
            macos='27.3.1', build='26C91', firmware='0.16.0', upstream_revision='99d7077fe9ae',
            cpu_count='8', memory_bytes='12345678900', battery='87%'))
        self.assertNotIn('PRIVATE', run.stdout + run.stderr)
        self.assertEqual(self.status('--expect', '000000000000').returncode, 1)

    def test_unknown_firmware_never_passes(self):
        self.command('ioreg', '''echo '"system-firmware-version" = "PRIVATE"' ''')
        self.command('pmset', 'exit 1')
        run = self.status()
        self.assertEqual(run.returncode, 2)
        self.assertNotIn('PRIVATE', run.stdout + run.stderr)
        self.assertIn('battery=unknown', run.stdout)
        self.assertIn('upstream_revision=unknown', run.stdout)

    def test_wrong_platform_or_argument(self):
        self.assertEqual(self.status('--expect', 'abcd').returncode, 2)
        self.command('uname', 'echo Linux')
        self.assertEqual(self.status().returncode, 2)
