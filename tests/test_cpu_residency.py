# SPDX-License-Identifier: GPL-2.0-only
import json
from pathlib import Path
import plistlib
import struct
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/cpu-residency.py'


def snapshot(n):
    start = 2**53
    data = {'Private': 'PRIVATE', 'low-power-mode': False, 'thermal-state': 0,
            'cpu-input-boosts': start + n}
    for prefix, levels, steps in [('cpu0-', (384000, 384000, 2400000), (2, 3, 5)),
                                  ('cpu1-', (1017600, 2438400), (6, 2))]:
        data.update({prefix + 'levels-khz': struct.pack(f'<{len(levels)}I', *levels),
                     prefix + 'residency-ms': [start + step*n for step in steps],
                     prefix + 'rate-limit-us': 80, prefix + 'scmi-status': 0,
                     prefix + 'level-changes': start + 5*n, prefix + 'csw-updates': start + 3*n})
    return data


class Residency(unittest.TestCase):
    def pair(self, a, b, code=0):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / f'PRIVATE{i}' for i in range(2)]
            for path, sample, fmt in zip(paths, (a, b), (plistlib.FMT_XML, plistlib.FMT_BINARY)):
                path.write_bytes(sample if isinstance(sample, bytes) else plistlib.dumps([sample], fmt=fmt))
            run = subprocess.run([sys.executable, SCRIPT, *paths], text=True, capture_output=True)
        self.assertEqual(run.returncode, code, run.stderr)
        self.assertNotIn('PRIVATE', run.stdout + run.stderr)
        if code:
            self.assertEqual(run.stdout, '')
        else:
            return json.loads(run.stdout)

    def test_cpu_residency_merges_equal_levels_and_keeps_cluster_intervals(self):
        data = self.pair(snapshot(0), snapshot(1))
        self.assertEqual(data['input_boosts'], 1)
        self.assertEqual(data['perf']['residency_ms_by_khz'], {'384000': 5, '2400000': 5})
        self.assertEqual(data['perf']['min_pct'], 50)
        self.assertEqual(data['prime']['min_pct'], 75)
        self.assertEqual(data['prime']['sampled_ms'], 8)
        self.assertEqual(data['prime']['level_changes'], 5)
        self.assertEqual(data['prime']['csw_updates'], 3)

    def test_cpu_residency_rejects_stale_or_incompatible_clusters(self):
        for key, value in [('thermal-state', 3), ('low-power-mode', True), ('cpu1-scmi-status', 1),
                           ('cpu1-rate-limit-us', 81), ('cpu0-levels-khz', b'bad'),
                           ('cpu1-levels-khz', struct.pack('<II', 1017600, 2500000)),
                           ('cpu1-residency-ms', [2**53]), ('cpu1-residency-ms', [2**53]*2),
                           ('cpu1-level-changes', 0), ('cpu0-csw-updates', True),
                           ('cpu-input-boosts', 0), ('cpu0-residency-ms', [2**53-1, 2**54, 2**54])]:
            with self.subTest(key=key, value=value):
                self.pair(snapshot(0), {**snapshot(1), key: value}, 2)

    def test_cpu_residency_rejects_bad_service_or_plist(self):
        for sample in (b'PRIVATE', b'<?xml version="1.0"?><plist><array>', plistlib.dumps([]),
                       plistlib.dumps([snapshot(0)]*2), {'PRIVATE': 0}):
            self.pair(sample, snapshot(1), 2)


if __name__ == "__main__":
    unittest.main()
