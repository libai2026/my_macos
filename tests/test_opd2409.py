# SPDX-License-Identifier: GPL-2.0-only
"""Exercise upstream's public sizing CLI. No device access or image creation."""
from pathlib import Path
import subprocess
import sys
import unittest

PACK = Path(__file__).resolve().parents[1] / 'upstream/tools/installer-pack'


def size(*options):
    return subprocess.run(
        [sys.executable, PACK, '--model', 'opd2409', '--layout', 'android-macos',
         '--disk-gib', '256', '--print-disk-size-mib', *options],
        text=True, capture_output=True, timeout=30,
    )


class Pad4Pro(unittest.TestCase):
    def test_dual_boot(self):
        # v0.16.0 reference sizes in MiB for 60,817,408 sectors. Using the
        # OnePlus partition boundary in error would add 104 MiB in each case.
        for android, expected in [(None, 205905), (64, 156755), (128, 91221)]:
            with self.subTest(android_gib=android):
                result = size(*(['--android-gib', str(android)] if android else []))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(int(result.stdout), expected)

    def test_rejects_oversubscription(self):
        result = size('--android-gib', '200')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('macos partition needs at least', result.stderr)


if __name__ == '__main__':
    unittest.main()
