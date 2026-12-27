# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the patched tablet backend on temporary OPD2409 partition files."""
import contextlib
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'upstream/tests/installer'))
import test_tablet as sim  # noqa: E402

ORDER = ('init_boot_a', 'vendor_boot_a', 'boot_a')


def digest(data):
    return hashlib.sha256(data).hexdigest()


class StockRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sim.TabletFlows.setUpClass()
        cls.addClassCleanup(sim.TabletFlows.tearDownClass)

    def setUp(self):
        flow = self.flow = sim.TabletFlows()
        self.addCleanup(flow.doCleanups)
        flow.setUp()
        self.stock = sim.opd2409_stock()
        pad = self.pad = flow.tablet(self.stock)
        pad.assembly.expected_model = 'opd2409'
        for name in ('proc/cmdline', 'run/erhai/abl-cmdline'):
            (pad.root / name).write_text(sim.ABL.replace('prjname=24926', 'prjname=24924') + '\n')
        self.original = self.triplet()
        install = flow.installer(pad, 'install', 'android-macos', sizes=dict(android=64))
        flow.run_installer(install)
        self.assertEqual(install.model['name'], 'opd2409')
        self.assertNotEqual(digest(self.triplet()['boot_a']), digest(self.original['boot_a']))
        self.backup = install.channel.esp_store(install.esp_device(pad.table)) / sim.tablet.BACKUP
        self.record = self.backup / 'backup.json'
        self.attempt = 0
        pad.events.clear()

    def triplet(self):
        return {name: (self.pad.root / 'dev/disk/by-partlabel' / name).read_bytes() for name in ORDER}

    def restore(self):
        self.attempt += 1
        return self.flow.installer(self.pad, 'restore-android', run=self.attempt)

    def check_restored(self):
        self.flow.run_installer(self.restore())
        self.assertEqual(self.pad.events, [('flash', name) for name in ORDER] + [
            ('table', 'gpt'), ('erase', 'userdata'), ('erase', 'metadata'), ('reboot',)])
        self.assertEqual(self.pad.table, self.stock)
        self.assertEqual(self.triplet(), self.original)

    def test_first_backup_and_restore(self):
        record = json.loads(self.record.read_bytes())
        self.assertEqual(record['serial'], 'FIXTURE')
        self.assertEqual(record['disk_guid'], self.stock.guid)
        self.assertEqual(record['android_source'], 'current-stock-layout')
        # The fake sgdisk emits text. The restore path parses table.txt, not gpt.bin.
        gpt = (self.backup / 'gpt.bin').read_bytes()
        table = (self.backup / 'table.txt').read_bytes()
        self.assertEqual(gpt, sim.host.captured(self.stock).encode())
        self.assertEqual(sim.parse(table.decode()), self.stock)
        self.assertEqual((digest(gpt), digest(table)), (record['gpt_sha256'], record['table_sha256']))
        for name, data in self.original.items():
            self.assertEqual((self.backup / 'android' / (name + '.img')).read_bytes(), data)
            self.assertEqual(record['android'][name], dict(bytes=len(data), sha256=digest(data)))
        # Installation leaves both auxiliary partitions alone. Make a skipped restore observable.
        for name in ORDER[:2]:
            (self.pad.root / 'dev/disk/by-partlabel' / name).write_bytes(bytes(len(self.original[name])))
        self.check_restored()

    def assert_refused(self, error, message):
        before = asdict(self.pad.table), self.pad.esp(), self.triplet()
        app = self.restore()
        with self.assertRaisesRegex(error, message), contextlib.redirect_stdout(self.flow.log):
            app.run()
        self.assertEqual(self.pad.events, [])
        self.assertFalse(any('--setrw' in cmd or '-o rw' in cmd for cmd in app.channel.commands))
        self.assertEqual((asdict(self.pad.table), self.pad.esp(), self.triplet()), before)

    def check_rejected(self, path, replacement, error, message):
        saved = path.read_bytes()
        try:
            if replacement is None:
                path.unlink()
            else:
                path.write_bytes(replacement)
            self.assert_refused(error, message)
        finally:
            path.write_bytes(saved)

    def test_missing_or_corrupt_triplet(self):
        for name, data in self.original.items():
            path = self.backup / 'android' / (name + '.img')
            with self.subTest(name=name, fault='missing'):
                self.check_rejected(path, None, FileNotFoundError, path.name)
            with self.subTest(name=name, fault='same length'):
                changed = data[:-1] + bytes([data[-1] ^ 1])
                self.check_rejected(path, changed, ValueError, 'Original Android triplet backup differs')
        self.check_restored()

    def test_unusable_record_or_partition_table(self):
        record = json.loads(self.record.read_bytes())
        table = self.backup / 'table.txt'
        self.check_rejected(self.record, None, ValueError, 'no backup')
        self.check_rejected(self.record, b'{', json.JSONDecodeError, 'Expecting')
        self.check_rejected(table, None, FileNotFoundError, 'table.txt')
        self.check_rejected(table, table.read_bytes() + b' ', ValueError, 'GPT backup differs')
        for field, value, reason in [('serial', 'OTHER', 'different tablet or disk'),
                                     ('disk_guid', 'FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF', 'different tablet or disk'),
                                     ('android_source', None, 'no original Android boot')]:
            with self.subTest(field=field):
                changed = json.dumps({**record, field: value}).encode()
                self.check_rejected(self.record, changed, ValueError, reason)
        parts = self.pad.table.parts
        other = replace(parts[0], guid='AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA')
        with patch.object(self.pad.table, 'parts', [other, *parts[1:]]):
            self.assert_refused(ValueError, 'Protected partitions differ')
        self.check_restored()

    def test_retry_after_each_completed_boot_write_before_gpt(self):
        table, esp = asdict(self.pad.table), self.pad.esp()
        for index, stop in enumerate(ORDER, 1):
            app = self.restore()
            flash = app.fb.flash

            def interrupt(name, path):
                flash(name, path)
                if name == stop:
                    raise sim.Stop()

            app.fb.flash = interrupt
            with self.assertRaises(sim.Stop), contextlib.redirect_stdout(self.flow.log):
                app.run()
            self.assertEqual(self.pad.events, [('flash', name) for name in ORDER[:index]])
            self.assertEqual((asdict(self.pad.table), self.pad.esp()), (table, esp))
            self.pad.events.clear()
        self.check_restored()

    def test_restore_refuses_slot_b_or_ambiguous_active_flags(self):
        a, b = (sim.BOOT_PARTN[name] for name in ('boot_a', 'boot_b'))
        active, inactive = sim.BOOT_FLAGS[a], sim.BOOT_FLAGS[b]
        for flags, error, reason in [
            ((inactive, active), ValueError, 'Only active slot A'),
            ((active, active), RuntimeError, 'Active boot slots'),
            ((inactive, inactive), RuntimeError, 'Active boot slots'),
        ]:
            with self.subTest(flags=flags), patch.dict(sim.BOOT_FLAGS, {a: flags[0], b: flags[1]}):
                self.assert_refused(error, reason)

    def test_retry_after_partial_boot_writes(self):
        table, esp = asdict(self.pad.table), self.pad.esp()
        for index, target in enumerate(ORDER):
            with self.subTest(target=target):
                device = self.pad.root / 'dev/disk/by-partlabel' / target
                original = self.original[target]
                device.write_bytes(bytes(b ^ 0xff for b in original))
                previous = device.read_bytes()
                app = self.restore()
                flash = app.fb.flash

                def cut(name, path):
                    if name != target:
                        return flash(name, path)
                    with device.open('r+b') as out:
                        out.write(path.read_bytes()[:sim.BLOCK])
                    raise sim.Stop()

                app.fb.flash = cut
                with self.assertRaises(sim.Stop), contextlib.redirect_stdout(self.flow.log):
                    app.run()
                self.assertEqual(device.read_bytes(), original[:sim.BLOCK] + previous[sim.BLOCK:])
                self.assertEqual(self.pad.events, [('flash', name) for name in ORDER[:index]])
                self.assertEqual((asdict(self.pad.table), self.pad.esp()), (table, esp))
                self.pad.events.clear()
        self.check_restored()

    def test_bad_gpt_verification_stops_before_erase(self):
        app = self.restore()
        run = app.channel.run

        def reject_verify(command, *args, **kwargs):
            if command.startswith('sgdisk --verify '):
                return 'GPT verification error'
            return run(command, *args, **kwargs)

        app.channel.run = reject_verify
        with self.assertRaisesRegex(ValueError, 'GPT verification failed'), contextlib.redirect_stdout(self.flow.log):
            app.run()
        self.assertEqual(self.pad.events, [('flash', name) for name in ORDER] + [('table', 'gpt')])
        self.assertEqual(self.triplet(), self.original)
        # The fake table has already changed. There is no longer a named ESP to retry from.
        self.assertEqual(self.pad.table, self.stock)
        self.assertFalse(app.has_esp(self.pad.table))
        self.assertIn('blockdev --setro ' + sim.CFG['disk'], app.channel.commands)


if __name__ == '__main__':
    unittest.main()
