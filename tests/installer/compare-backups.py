#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Generate backups with the v1.1.0 installer and read the offline copies with both versions."""
import contextlib
from dataclasses import replace
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
candidate = Path(sys.argv.pop(1)).resolve()
sys.path.insert(0, str(candidate / 'tests/installer'))
import test_tablet as sim  # noqa: E402
import layout  # noqa: E402


class BackupMigration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boot = sim.host.sealed_android(sim.host.make_arm64_image(), sim.VERSION_PROPS)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        stock = sim.host.model_stock_table(sim.host.MODEL_SUPER_LAST['opd2409'])
        sectors = layout.DISK_PRESETS[256]
        stock = replace(stock, sectors=sectors, last=sectors - 6,
                        parts=stock.parts[:-1] + [replace(stock.parts[-1], last=sectors - 6)])
        self.serial = sim.host.FakeSerial(stock, self.boot)
        self.serial.project_id = '24924'
        args = SimpleNamespace(work=self.root / 'work', bundle=None, serial=sim.host.SERIAL,
                               android_backup=None, erase_android=False, execute=False)
        self.host = sim.main.Installer(args, sim.host.FakeFastboot(self.serial), self.serial)
        self.host.read_tablet(self.serial.inspect())
        self.assertEqual(self.host.model['name'], 'opd2409')
        self.dest = self.root / 'copy'

    def copy(self, source):
        tool = ROOT / 'scripts/save-android-backup.py'
        result = subprocess.run([sys.executable, tool, source, '--save-to', self.dest],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(sim.host.SERIAL, result.stdout + result.stderr)
        self.assertNotIn(str(source), result.stdout + result.stderr)
        self.assertEqual((source / 'backup.json').read_bytes(), (self.dest / 'backup.json').read_bytes())
        for name in layout.BOOTLOADER:
            path = Path('bootloader') / (name + '.img')
            self.assertEqual((source / path).exists(), (self.dest / path).exists(), name)
            if (source / path).exists():
                self.assertEqual((self.dest / path).read_bytes(), self.serial.live[name])
        record = json.loads((self.dest / 'backup.json').read_bytes())
        self.assertEqual(self.host.original_table(self.dest, record), self.host.table)
        self.assertEqual(self.host.original_boot(self.dest, record), self.dest / 'android')
        return result.stdout + result.stderr

    def test_new_host_record_with_one_partition_absent(self):
        del self.serial.live['engineering_cdt_b']
        source = self.host.backup(self.host.boot_info())
        self.assertEqual(set(json.loads((source / 'backup.json').read_bytes())['bootloader']),
                         set(layout.BOOTLOADER) - {'engineering_cdt_b'})
        self.assertNotIn('未列入', self.copy(source))

    def test_tablet_adds_files_without_replacing_the_old_record(self):
        info = self.host.boot_info()
        source = self.host.backup({name: info[name] for name in layout.TRIPLET})
        record = source / 'backup.json'
        old = json.loads(record.read_bytes())
        del old['bootloader']
        record.write_text(json.dumps(old))
        # The ESP writer needs only its work directory, the saved backup and the fake channel.
        tablet = sim.tablet.TabletInstaller.__new__(sim.tablet.TabletInstaller)
        tablet.channel, tablet.work, tablet.backup_source = self.serial, self.root / 'tablet', source
        esp = self.root / 'esp'
        tablet.esp_backup(esp)
        kept = esp / sim.tablet.BACKUP
        self.assertEqual(record.read_bytes(), (kept / 'backup.json').read_bytes())
        self.assertIn('未列入', self.copy(kept))

    def test_changed_vendor_boot_refuses_the_saved_triplet(self):
        self.copy(self.host.backup(self.host.boot_info()))
        record = json.loads((self.dest / 'backup.json').read_bytes())
        updated = sim.host.sealed_boot(b'newer vendor_boot_a')
        self.serial.live['vendor_boot_a'] = updated
        self.serial.slots = sim.host.slots_line(updated)
        self.host.read_tablet(self.serial.inspect())
        with self.assertRaisesRegex(ValueError, 'Android was updated after this backup'):
            self.host.original_boot(self.dest, record)
        self.assertFalse(self.host.fb.commands)

    def test_ota_or_slot_b_stops_android_repartition(self):
        for state, message in [('b', 'Android is in slot B'), ('updating', 'has not finished a system update')]:
            self.serial.slots = sim.host.slots_line(self.serial.live['vendor_boot_a'], android=state)
            self.host.read_tablet(self.serial.inspect())
            with self.subTest(state=state), self.assertRaisesRegex(ValueError, message):
                self.host.check_slot(android=True, keep=False)
        self.assertFalse(self.serial.commands)
        self.assertFalse(self.host.fb.commands)


if __name__ == '__main__':
    unittest.main()
