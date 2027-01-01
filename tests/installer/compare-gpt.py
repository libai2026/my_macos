#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare the GPT write boundary on fake serial channels, including the patched release candidate."""
import contextlib
from dataclasses import replace
import io
from pathlib import Path
import sys
import unittest

tree = Path(sys.argv.pop(1)).resolve()
version = (tree / 'VERSION').read_text().strip()
role = sys.argv.pop(1)
if version != {'release': '1.2.0', 'candidate': '1.2.0', 'downstream': '1.0.1'}.get(role):
    raise ValueError('unexpected installer version')
sys.path.insert(0, str(tree / 'tests/installer'))
import test_install as sim  # noqa: E402
import layout  # noqa: E402

CLEAN = 'No problems found. 1230 free sectors available.'
MIXED = 'Main header: ERROR\n' + CLEAN
BAD = 'Problem: The secondary header\'s alternate LBA pointer is incorrect.\nIdentified 1 problems!'
GUARDED = role != 'release'
VERIFY = 'sgdisk --verify ' + layout.CFG['disk']


class WriteBoundary(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        stock = sim.model_stock_table(sim.MODEL_SUPER_LAST['opd2409'])
        sectors = layout.DISK_PRESETS[256]
        self.old = replace(stock, sectors=sectors, last=sectors - 6,
                           parts=stock.parts[:-1] + [replace(stock.parts[-1], last=sectors - 6)])
        plan = layout.plan(self.old, 'android-macos', 0, android_gib=64)
        self.new = replace(plan, parts=[replace(p, guid=p.guid or sim.GUID) for p in plan.parts])
        self.serial = sim.FakeSerial(self.old, b'unused')
        self.serial.project_id = '24924'
        self.app = sim.main.Installer.__new__(sim.main.Installer)
        self.app.channel = self.serial

    def replay(self, before, after, *, stops, written):
        run = self.serial.run

        def respond(command):
            output = run(command)
            if command == VERIFY:
                return before if self.serial.table == self.old else after
            return output

        self.serial.run = respond
        with self.assertRaisesRegex(ValueError, 'GPT verification failed') if stops else contextlib.nullcontext():
            self.app.write_table(self.old, self.new, layout.commands(self.old, self.new))
        self.assertEqual(self.serial.table, self.new if written else self.old)
        operations = [c.split()[1].split('=')[0] for c in self.serial.commands
                      if c.startswith(('sgdisk ', 'blockdev '))]
        expected = ['--verify'] if GUARDED else []
        if written:
            expected.extend(['--setrw', '--set-alignment', '--verify'])
        self.assertEqual(operations, expected)

    def test_clean_pair_proceeds(self):
        self.replay(CLEAN, CLEAN, stops=False, written=True)

    def test_bad_alternate_lba_on_both_reads(self):
        self.replay(BAD, BAD, stops=True, written=not GUARDED)

    def test_mixed_diagnostic_before_write(self):
        self.replay(MIXED, CLEAN, stops=GUARDED, written=not GUARDED)

    def test_mixed_diagnostic_after_write(self):
        self.replay(CLEAN, MIXED, stops=GUARDED, written=True)


if __name__ == '__main__':
    unittest.main()
