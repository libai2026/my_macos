# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the patched tablet backend on temporary OPD2409 partition files."""
import contextlib
from dataclasses import asdict, replace
import hashlib
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'upstream/tests/installer'))
import test_tablet as sim  # noqa: E402

ORDER = ('init_boot_a', 'vendor_boot_a', 'boot_a')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sgdisk(disk, *args):
    return subprocess.run(['sgdisk', *args, disk], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          env=dict(os.environ, LC_ALL='C'), text=True, check=True, timeout=30).stdout


class GptInterruption(unittest.TestCase):
    def test_old_and_new_gpt_sectors_on_a_regular_file(self):
        # An ordinary file uses 512-byte logical sectors. Only the GPT diagnostics cross into the installer.
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp) / 'scratch'
            with disk.open('xb') as f:
                f.truncate(8 << 20)

            sgdisk(disk, '-o', '-n1:2048:4095', '-c1:userdata', '-n2:4096:8191', '-c2:macos_esp')
            old = disk.read_bytes()
            sgdisk(disk, '-d2', '-d1', '-n1:2048:8191', '-c1:userdata')
            new = disk.read_bytes()
            # Split each copy into a header and its entry array, using the offsets in the fixture itself.
            regions = []
            for offset in (512, len(old) - 512):
                header = sim.main.boot_slot.Header._make(sim.main.boot_slot.HEADER.unpack_from(old, offset))
                start = header.entries * 512
                regions.extend((slice(offset, offset + 512), slice(start, start + header.count * header.entry_size)))
            self.assertTrue(all(old[r] != new[r] for r in regions))
            app = sim.main.Installer.__new__(sim.main.Installer)
            app.channel = Mock()
            for mask in range(16):
                with self.subTest(mask=mask):
                    mixed = bytearray(old)
                    for bit, region in enumerate(regions):
                        if mask & (1 << bit):
                            mixed[region] = new[region]
                    disk.write_bytes(mixed)
                    app.channel.run.reset_mock()
                    app.channel.run.return_value = sgdisk(disk, '--verify')
                    if mask in (0, 15):
                        app.verify_gpt()
                    else:
                        with self.assertRaisesRegex(ValueError, 'GPT verification failed'):
                            app.verify_gpt()
                    app.channel.run.assert_called_once_with('sgdisk --verify ' + sim.CFG['disk'])
                    self.assertEqual(disk.read_bytes(), mixed)

            # One damaged signature can be reconstructed in memory and reported as a success.
            damaged = bytearray(new)
            damaged[512] ^= 1
            disk.write_bytes(damaged)
            report = sgdisk(disk, '--verify')
            self.assertIn('Main header: ERROR', report)
            self.assertIn('No problems found.', report)
            app.channel.run.return_value = report
            with self.assertRaisesRegex(ValueError, 'GPT verification failed'):
                app.verify_gpt()
            self.assertEqual(disk.read_bytes(), damaged)
            app.channel.run.return_value = ("Caution: Partition 1 doesn't begin on a 2048-sector boundary.\n"
                                            "No problems found. 1230 free sectors available.")
            app.verify_gpt()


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
        pad = self.pad = self.new_pad('tablet')
        self.original = self.triplet()
        install = flow.installer(pad, 'install', 'android-macos', sizes=dict(android=64))
        flow.run_installer(install)
        self.assertEqual(install.model['name'], 'opd2409')
        self.assertNotEqual(digest(self.triplet()['boot_a']), digest(self.original['boot_a']))
        self.backup = install.channel.esp_store(install.esp_device(pad.table)) / sim.tablet.BACKUP
        self.record = self.backup / 'backup.json'
        self.attempt = 0
        pad.events.clear()

    def new_pad(self, label):
        pad = self.flow.tablet(self.stock, name=label)
        pad.assembly.expected_model = 'opd2409'
        for name in ('proc/cmdline', 'run/erhai/abl-cmdline'):
            (pad.root / name).write_text(sim.ABL.replace('prjname=24926', 'prjname=24924') + '\n')
        return pad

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

    def test_menu_without_project_checks_serial_and_opd2409_gpt(self):
        (self.pad.root / 'proc/cmdline').write_text(sim.UEFI + '\n')
        identity = self.pad.root / 'run/erhai/abl-cmdline'
        identity.write_text('androidboot.serialno=FIXTURE\n')
        app = self.flow.installer(self.pad, 'update')
        with contextlib.redirect_stdout(self.flow.log):
            app.connect()
            self.assertEqual(app.model['name'], 'opd2409')
            # Change the copied identity after the local backend selected its serial.
            identity.write_text('androidboot.serialno=OTHER\n')
            with self.assertRaisesRegex(ValueError, 'different tablet'):
                app.connect()
            identity.write_text('androidboot.serialno=FIXTURE oplusboot.prjname=24926\n')
            # 24926 is shared across variants. GPT must still select this model.
            app.connect()
            self.assertEqual(app.model['name'], 'opd2409')
            identity.write_text('androidboot.serialno=FIXTURE oplusboot.prjname=99999\n')
            with self.assertRaisesRegex(ValueError, 'Wrong board project ID'):
                app.connect()
        self.assertEqual(self.pad.events, [])

    def test_backup_after_slot_metadata_change_is_refused_on_both_routes(self):
        parts = self.pad.table.parts
        swapped = list(parts)
        swapped[5] = replace(parts[5], kind=parts[6].kind)
        swapped[6] = replace(parts[6], kind=parts[5].kind)
        flags = list(parts)
        flags[5] = replace(parts[5], flags=f'{int(parts[5].flags, 16) ^ 1:016X}')
        for field, changed in [('type', swapped), ('flags', flags)]:
            with self.subTest(field=field), patch.object(self.pad.table, 'parts', changed):
                self.reject_both_restores('types or flags differ.*Android update or slot change may')
        self.check_restored()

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
        self.assertFalse(any('--setrw' in cmd for cmd in app.channel.commands))
        self.check_mounts(app.channel.commands)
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

    def reject_both_restores(self, reason):
        self.assert_refused(ValueError, reason)
        host = self.recovery_host(self.backup, self.pad.table)
        with contextlib.redirect_stdout(self.flow.log):
            host.connect()
            with self.assertRaisesRegex(ValueError, reason):
                host.restore_android()
        self.assertFalse(any('flash' in c or c[0] in ('erase', 'reboot') for c in host.fb.commands))
        self.assertFalse(any('--setrw' in c or 'reboot-bootloader' in c for c in host.channel.commands))

    def test_matching_record_cannot_override_live_partition_sizes(self):
        saved = self.record.read_bytes()
        for name, data in self.original.items():
            path = self.backup / 'android' / (name + '.img')
            for changed in (data[:-1], data + b'\0'):
                with self.subTest(name=name, size=len(changed)):
                    record = json.loads(saved)
                    record['current'][name] = record['android'][name] = dict(bytes=len(changed), sha256=digest(changed))
                    path.write_bytes(changed)
                    self.record.write_text(json.dumps(record))
                    self.reject_both_restores('Original Android triplet backup differs')
            path.write_bytes(data)
        self.record.write_bytes(saved)
        self.check_restored()

    def test_restore_source_and_original_record_consistency(self):
        saved = self.record.read_bytes()
        for field, reason in [('source', 'no original Android boot'), ('hash', 'triplet backup differs'),
                              ('bytes', 'triplet backup differs')]:
            with self.subTest(field=field):
                record = json.loads(saved)
                entry = record['current']['boot_a']
                if field == 'source':
                    record['android_source'] = 'unknown'
                elif field == 'hash':
                    entry['sha256'] = '0' * 64
                else:
                    entry['bytes'] = float(entry['bytes'])
                self.record.write_text(json.dumps(record))
                self.reject_both_restores(reason)
                self.backup_cli(self.backup, success=False)
        # An external original can legitimately differ from the installed boot at capture.
        record = json.loads(saved)
        record['android_source'] = 'host-archive'
        record['current']['boot_a']['sha256'] = digest(self.triplet()['boot_a'])
        self.record.write_text(json.dumps(record))
        self.backup_cli(self.backup)
        self.check_restored()

    def test_non_original_boot_refused_at_capture_restore_and_offline(self):
        path = self.backup / 'android/boot_a.img'
        record = json.loads(self.record.read_bytes())
        record['android_source'] = 'host-archive'
        for marker, reason in [(sim.main.INSTALLER_MARK, 'RAM installer'), (b'erhai.boot=mainline', 'Linux'),
                               (sim.main.STAGE0_META_MAGIC, 'already carries Stage 0')]:
            with self.subTest(marker=marker):
                data = marker + self.original['boot_a'][len(marker):]
                path.write_bytes(data)
                record['android']['boot_a']['sha256'] = digest(data)
                self.record.write_text(json.dumps(record))
                self.reject_both_restores(reason)
                self.backup_cli(self.backup, success=False)
                host = self.recovery_host(self.backup, self.pad.table)
                host.args.android_backup = path.parent
                with contextlib.redirect_stdout(self.flow.log):
                    host.connect()
                    with self.assertRaisesRegex(ValueError, reason) as error:
                        host.backup(host.boot_info())
                self.assertNotIn('flash ', str(error.exception))
                self.assertFalse((host.work / 'backup/backup.json').exists())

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

    def backup_cli(self, folder, *options, success=True):
        result = subprocess.run([sys.executable, ROOT / 'scripts/save-android-backup.py', folder, *options],
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        for private in ('FIXTURE', self.stock.guid, str(self.backup)):
            self.assertNotIn(private, result.stdout + result.stderr)

    def test_offline_copy_is_independent_and_usable_by_host_preview(self):
        dest = self.flow.dir / 'private-copy'
        (self.backup / 'unrelated.txt').write_text('excluded')
        self.backup_cli(self.backup, '--save-to', dest)
        expected = {'backup.json', 'table.txt', 'gpt.bin'} | {f'android/{n}.img' for n in ORDER}
        self.assertEqual({str(p.relative_to(dest)) for p in dest.rglob('*') if p.is_file()}, expected)
        for path in [dest, *dest.rglob('*')]:
            self.assertFalse(path.stat().st_mode & 0o077)
        self.backup_cli(self.backup, '--save-to', dest, success=False)
        self.backup.rename(self.backup.with_name('removed'))
        self.backup_cli(dest)
        # A host can still preview the stock layout after the on-tablet ESP has disappeared.
        args = self.restore().args
        args.backup, args.erase_android, args.execute = dest, False, False
        channel = sim.host.FakeSerial(self.stock, self.original['boot_a'])
        channel.project_id = '24924'
        host = sim.main.Installer(args, sim.host.FakeFastboot(channel), channel)
        with contextlib.redirect_stdout(self.flow.log):
            host.read_tablet(channel.inspect())
            host.restore_android()
        self.assertIn('Read-only recovery plan', self.flow.log.getvalue())
        self.assertFalse(host.fb.commands)
        self.assertFalse(any('--setrw' in c for c in channel.commands))
        self.assertEqual(self.pad.events, [])

    def recovery_host(self, folder, table):
        args = self.restore().args
        args.backup = folder
        args.installer_image = self.flow.dir / 'mock-installer.img'
        args.installer_image.write_bytes(self.flow.fx.installer_bytes)
        channel = sim.host.FakeSerial(table, self.triplet()['boot_a'])
        channel.project_id = '24924'
        host = sim.main.Installer(args, sim.host.FakeFastboot(channel), channel)
        # Keep both connections inside the fake serial transport.
        host.reconnect = host.connect
        return host

    def test_host_restores_independent_copy_before_and_after_table_change(self):
        dest = self.flow.dir / 'saved'
        self.backup_cli(self.backup, '--save-to', dest)
        installed = self.pad.table
        app = self.restore()
        write = app.write_table

        def interrupted(*args):
            write(*args)
            raise sim.Stop()

        app.write_table = interrupted
        with self.assertRaises(sim.Stop), contextlib.redirect_stdout(self.flow.log):
            app.run()
        self.assertEqual(self.pad.table, self.stock)
        self.assertEqual(self.pad.events, [('flash', n) for n in ORDER] + [('table', 'gpt')])
        self.backup.rename(self.backup.with_name('removed'))
        for table in (installed, self.pad.table):
            with self.subTest(already_stock=table == self.stock):
                host = self.recovery_host(dest, table)
                for name in ORDER[:2]:
                    host.channel.live[name] = bytes(len(self.original[name]))
                with contextlib.redirect_stdout(self.flow.log):
                    host.connect()
                    host.restore_android()
                self.assertEqual(host.channel.table, self.stock)
                self.assertEqual(host.channel.live, self.original)
                self.assertEqual(sum(c.startswith('sgdisk --set-alignment') for c in host.channel.commands),
                                 int(table != self.stock))
                writes = [c if c[0] != '-S' else c[2:4] for c in host.fb.commands if c[0] != 'getvar' and c[0] != 'boot']
                self.assertEqual(writes, [('flash', 'boot_a'), ('erase', 'userdata'), ('erase', 'metadata'),
                                          *[('flash', n) for n in ORDER], ('reboot',)])
        self.backup_cli(dest)

    def test_host_stops_if_gpt_changes_while_parking_boot(self):
        dest = self.flow.dir / 'saved'
        self.backup_cli(self.backup, '--save-to', dest)
        for table, fault in [(self.pad.table, 'guid'), (self.pad.table, 'secondary'), (self.stock, 'secondary')]:
            with self.subTest(already_stock=table == self.stock, fault=fault):
                host = self.recovery_host(dest, table)
                channel = host.channel

                def reconnect():
                    if fault == 'guid':
                        changed = replace(table.part('userdata'), guid='AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA')
                        channel.table = replace(table, parts=[changed if p.name == 'userdata' else p for p in table.parts])
                    else:
                        run = channel.run

                        def damaged(command, **kwargs):
                            if command.startswith('sgdisk --verify '):
                                return 'Backup header: ERROR\nNo problems found. 1230 free sectors available.'
                            return run(command, **kwargs)

                        channel.run = damaged
                    host.connect()

                host.reconnect = reconnect
                reason = 'GPT changed since planning' if fault == 'guid' else 'GPT verification failed'
                with contextlib.redirect_stdout(self.flow.log):
                    host.connect()
                    with self.assertRaisesRegex(ValueError, reason):
                        host.restore_android()
                self.assertEqual([c[-2] for c in host.fb.commands if 'flash' in c], ['boot_a'])
                self.assertEqual(channel.live['boot_a'], self.flow.fx.installer_bytes)
                self.assertFalse(any(c[0] in ('erase', 'reboot') for c in host.fb.commands))
                self.assertFalse(any('--setrw' in c or '--delete=' in c for c in channel.commands))
                self.assertEqual(channel.commands.count('reboot-bootloader'), 1)
        self.backup_cli(dest)

    def test_offline_copy_rejects_damage_and_links(self):
        dest = self.flow.dir / 'failed-copy'

        def refused():
            self.backup_cli(self.backup, '--save-to', dest, success=False)
            self.assertFalse(dest.exists())

        for rel in ('gpt.bin', 'table.txt', 'android/boot_a.img', 'backup.json'):
            path = self.backup / rel
            data = path.read_bytes()
            path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
            refused()
            path.write_bytes(data)
            saved = path.rename(path.with_suffix('.saved'))
            refused()
            path.symlink_to(saved)
            refused()
            path.unlink()
            saved.rename(path)
        source = (self.backup / 'android').rename(self.backup / 'hidden')
        (self.backup / 'android').symlink_to(source)
        refused()

    def test_offline_copy_rejects_bad_bootloader_records_and_links(self):
        dest = self.flow.dir / 'failed-copy'
        folder = self.backup / 'bootloader'
        record = json.loads(self.record.read_bytes())
        data = b'x'
        entry = dict(bytes=len(data), sha256=digest(data))

        def refused(entries):
            self.record.write_text(json.dumps(dict(record, bootloader=entries)))
            self.backup_cli(self.backup, '--save-to', dest, success=False)
            self.assertFalse(dest.exists())

        valid = {'abl_a': entry}
        refused(valid)
        folder.mkdir()
        refused(valid)
        image = folder / 'abl_a.img'
        image.write_bytes(data)
        for invalid in (None, [], {'other': entry}, {'abl_a': None},
                        {'abl_a': dict(entry, bytes=True)}, {'abl_a': dict(entry, bytes=2)},
                        {'abl_a': dict(entry, sha256=digest(b'y'))}):
            with self.subTest(entries=invalid):
                refused(invalid)
        image.write_bytes(b'')
        refused({})
        image.write_bytes(data)
        saved = image.rename(folder / 'saved')
        image.symlink_to(saved)
        refused(valid)
        refused({})
        image.unlink()
        saved.rename(image)
        hidden = folder.rename(self.backup / 'hidden')
        folder.symlink_to(hidden)
        refused(valid)
        refused({})

    def test_offline_copy_rechecks_files_added_after_the_record(self):
        tool = runpy.run_path(str(ROOT / 'scripts/save-android-backup.py'))
        dest = self.flow.dir / 'incomplete'
        folder = self.backup / 'bootloader'
        folder.mkdir()
        image = folder / 'engineering_cdt_b.img'
        image.write_bytes(b'old')
        copy = tool['shutil'].copyfileobj

        def changed(src, dst):
            if Path(src.name) == changed_file:
                dst.write(replacement)
            else:
                copy(src, dst)

        for changed_file, replacement in [(image, b'new'), (self.record, self.record.read_bytes() + b' ')]:
            with self.subTest(file=changed_file.name), patch.object(tool['shutil'], 'copyfileobj', side_effect=changed):
                with self.assertRaisesRegex(tool['BackupError'], '副本'):
                    tool['save'](self.backup, dest)
            self.assertFalse(dest.exists())
        self.assertEqual(image.read_bytes(), b'old')

    def test_offline_copy_stops_on_io_failure_or_other_model(self):
        dest = self.flow.dir / 'incomplete'
        tool = runpy.run_path(str(ROOT / 'scripts/save-android-backup.py'))
        with patch.object(tool['shutil'], 'copyfileobj', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                tool['save'](self.backup, dest)
        self.assertFalse(dest.exists())
        self.backup_cli(self.backup)
        other = sim.host.stock_table()
        data = sim.host.captured(other).encode()
        (self.backup / 'table.txt').write_bytes(data)
        record = dict(json.loads(self.record.read_bytes()), disk_guid=other.guid, table_sha256=digest(data))
        self.record.write_text(json.dumps(record))
        self.backup_cli(self.backup, '--save-to', dest, success=False)
        self.assertFalse(dest.exists())

    def install_server(self, mode, damaged=True, report=None):
        def fault(app):
            run = app.channel.run

            def verify(command, *args, **kwargs):
                if command.startswith('sgdisk --verify '):
                    if report is not None:
                        return report
                    return 'Backup header: ERROR\nNo problems found. 1230 free sectors available.'
                return run(command, *args, **kwargs)

            app.channel.run = verify

        self.start_ui(fault if damaged else None, mode)
        self.server.handle(dict(action='layout', id='android-macos', sizes={'android': 64} if mode == 'install' else {}))
        self.server.handle(dict(action='default_account'))
        self.assertEqual(self.sent[-1]['screen'], 'confirm', self.sent[-1])
        commands = self.confirm_ui('error' if damaged else 'done')
        if damaged:
            self.assertEqual(self.sent[-1]['step'], 'check')
            self.assertIn('GPT verification failed', self.sent[-1]['detail'])
            self.server.handle(dict(action='poweroff'))
            self.assertEqual(self.power, ['poweroff'])
            self.assertFalse(any('--setrw' in c for c in commands))
            self.check_mounts(commands)
            self.assertFalse(any('--backup=' in c for c in commands))

    def reject_preflight(self, mode, reason, layout='android-macos', fault=None):
        before = self.pad.esp(), self.triplet(), asdict(self.pad.table)
        self.start_ui(fault, selected=mode)
        if mode != 'update':
            self.server.handle(dict(action='layout', id=layout))
            self.server.handle(dict(action='default_account'))
        self.assertEqual(self.sent[-1]['screen'], 'confirm', self.sent[-1])
        commands = self.confirm_ui('error')
        self.assertEqual(self.sent[-1]['step'], 'check')
        self.assertRegex(self.sent[-1]['detail'], reason)
        self.server.handle(dict(action='poweroff'))
        self.assertEqual(self.power, ['poweroff'])
        self.assertFalse(any('--setrw' in c for c in commands))
        self.check_mounts(commands)
        self.assertEqual(self.pad.events, [])
        self.assertEqual((self.pad.esp(), self.triplet(), asdict(self.pad.table)), before)

    def test_damaged_first_backup_stops_install_and_reinstall(self):
        path = self.backup / 'android/boot_a.img'
        data = path.read_bytes()
        path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        for mode in ('install', 'reinstall-macos'):
            with self.subTest(mode=mode):
                self.reject_preflight(mode, 'triplet backup differs')
        path.write_bytes(data)
        saved = self.record.read_bytes()
        self.record.write_text(json.dumps(dict(json.loads(saved), serial='OTHER')))
        self.reject_preflight('reinstall-macos', 'different tablet')
        self.record.write_bytes(b'{')
        self.reject_preflight('install', 'backup record')
        self.record.unlink()
        self.reject_preflight('install', 'backup record')
        self.record.write_bytes(saved)
        path.unlink()
        self.reject_preflight('reinstall-macos', 'incomplete')
        # A null record with even one remaining Android file is not an empty backup.
        self.record.write_text(json.dumps(dict(json.loads(saved), android_source=None, android={})))
        self.reject_preflight('install', 'incomplete')

    def test_resume_checks_saved_original_before_userdata_erase(self):
        app = self.flow.installer(self.pad, 'install', 'android-macos', run=50, sizes=dict(android=64))
        self.flow.stop_after(app, 'format:macos_esp')
        self.pad.events.clear()
        self.assertNotIn('erase:userdata', json.loads(self.pad.esp()[sim.tablet.STATE])['completed'])
        path = self.backup / 'android/init_boot_a.img'
        data = path.read_bytes()
        path.write_bytes(bytes(len(data)))
        self.reject_preflight('install', 'triplet backup differs')
        path.write_bytes(data)
        missing = self.backup.rename(self.backup.with_name('missing'))
        self.reject_preflight('install', 'backup record')
        self.reject_preflight('install', 'backup record', layout='macos')
        missing.rename(self.backup)
        self.install_server('install', damaged=False)
        self.assertIn(('erase', 'userdata'), self.pad.events)

    def damage_live_footer(self):
        path = self.pad.root / 'dev/disk/by-partlabel/boot_a'
        data = path.read_bytes()
        self.assertEqual(data[-64:-60], b'AVBf')
        path.write_bytes(data[:-60] + bytes(60))
        self.assertFalse(sim.tablet.TabletInstaller.inspect_boot(path)[0])

    def test_interrupted_update_checks_backup_before_writes(self):
        path = self.backup / 'android/boot_a.img'
        data = path.read_bytes()
        path.write_bytes(bytes(len(data)))
        self.damage_live_footer()
        self.reject_preflight('update', 'triplet backup differs')
        path.write_bytes(data)
        self.start_ui(selected='update')
        self.confirm_ui('done')
        self.assertIn(('flash', 'boot_a'), self.pad.events)
        self.assertIn(b'STEP boot', self.pad.esp()[sim.tablet.LOG])

    def test_update_preserves_interrupted_reinstall_and_first_backup(self):
        first = self.flow.installer(self.pad, 'reinstall-macos', run=50)
        self.flow.stop_after(first, 'files:macos_esp')

        def recovery_files():
            return {k: v for k, v in self.pad.esp().items()
                    if k == sim.tablet.STATE or k.startswith(sim.tablet.BACKUP + '/')}

        def check_recovery_files(expected):
            actual = recovery_files()
            # A missing journal should not generate a diff of several MiB of boot images.
            self.assertEqual(actual.keys(), expected.keys())
            for name, data in expected.items():
                self.assertTrue(actual[name] == data, name)

        saved = recovery_files()
        self.assertEqual(json.loads(saved[sim.tablet.STATE])['mode'], 'reinstall-macos')
        self.assertEqual(saved[sim.tablet.BACKUP + '/android/boot_a.img'], self.original['boot_a'])
        self.pad.events.clear()
        self.start_ui(selected='update')
        self.confirm_ui('done')
        check_recovery_files(saved)
        self.start_ui(selected='reinstall-macos')
        self.assertEqual(self.sent[0]['installed']['version'], 'test-update')
        self.assertEqual(self.server.stopped, json.loads(saved[sim.tablet.STATE]))
        check_recovery_files(saved)
        self.flow.run_installer(self.flow.installer(self.pad, 'reinstall-macos', run=51))
        del saved[sim.tablet.STATE]
        check_recovery_files(saved)

    def test_normal_update_does_not_consume_original(self):
        (self.backup / 'android/boot_a.img').unlink()
        self.start_ui(selected='update')
        self.confirm_ui('done')
        self.assertNotIn(('flash', 'boot_a'), self.pad.events)
        self.assertNotIn('installer-device boot-info', self.server.installer.channel.commands)

    def test_no_original_reinstall_needs_intact_live_boot(self):
        self.backup.rename(self.backup.with_name('absent'))
        (self.backup / 'lun4-gpt').mkdir(parents=True)
        self.install_server('reinstall-macos', damaged=False)
        self.assertIsNone(json.loads(self.record.read_bytes())['android_source'])
        self.install_server('reinstall-macos', damaged=False)
        app = self.flow.installer(self.pad, 'reinstall-macos', run=50)
        self.flow.stop_after(app, 'format:macos_esp')
        self.pad.events.clear()
        self.damage_live_footer()
        for mode in ('reinstall-macos', 'install'):
            with self.subTest(mode=mode):
                self.reject_preflight(mode, 'cut short')

    def test_android_layout_needs_android_input_before_erase(self):
        app = self.flow.installer(self.pad, 'install', 'macos', run=50)
        self.flow.run_installer(app)
        self.pad.events.clear()
        self.backup.rename(self.backup.with_name('absent'))
        self.reject_preflight('install', 'Android boot image|no-Android')

    def test_macos_only_rejects_unusable_backup_after_cut(self):
        self.damage_live_footer()
        path = self.backup / 'android/boot_a.img'
        data = path.read_bytes()[:-60] + bytes(60)
        path.write_bytes(data)
        record = json.loads(self.record.read_bytes())
        for key in ('android', 'current'):
            record[key]['boot_a']['sha256'] = digest(data)
        self.record.write_text(json.dumps(record))
        self.reject_preflight('install', 'invalid AVB footer', layout='macos')

    def test_boot_capacity_checked_before_install(self):
        boot = self.pad.root / 'dev/disk/by-partlabel/boot_a'
        live = boot.read_bytes()
        for size in (len(live) - sim.BLOCK, len(live) + sim.BLOCK):
            with self.subTest(size=size):
                boot.write_bytes(live[:size].ljust(size, b'\0'))
                self.reject_preflight('install', 'boot_a size differs')
        boot.write_bytes(live)
        self.install_server('reinstall-macos', damaged=False)

    def test_incompatible_android_kernel_stops_before_partitioning(self):
        boot = self.backup / 'android/boot_a.img'
        record = json.loads(self.record.read_bytes())
        oversized = sim.host.make_arm64_image(image_size=sim.HOOK['BRANCH_LIMIT'] + sim.HOOK['PAGE'])
        for kernel, reason in [(bytes(4096), 'Android kernel'), (oversized, 'Stage 0 placement')]:
            with self.subTest(reason=reason):
                sim.HOOK['seal_boot_image'](sim.host.make_v4_android_raw(kernel), sim.host.BOOT_BYTES, None,
                                            sim.host.AVBTOOL, boot)
                parsed = sim.HOOK['read_android_v4'](boot.read_bytes())
                self.assertEqual(parsed['kernel'], kernel)
                self.assertIsNotNone(parsed['avb'])
                for key in ('current', 'android'):
                    record[key]['boot_a']['sha256'] = digest(boot.read_bytes())
                self.record.write_text(json.dumps(record))
                self.reject_preflight('install', reason)

    def test_resume_rechecks_auxiliary_boot_partitions(self):
        app = self.flow.installer(self.pad, 'install', 'android-macos', run=50, sizes=dict(android=64))
        self.flow.stop_after(app, 'format:macos_esp')
        self.pad.events.clear()
        for name in ORDER[:2]:
            with self.subTest(name=name):
                path = self.pad.root / 'dev/disk/by-partlabel' / name
                path.write_bytes(bytes(len(self.original[name])))
                self.reject_preflight('install', 'Live ' + name + ' differ')
                path.write_bytes(self.original[name])
        self.install_server('install', damaged=False)
        self.assertTrue(self.server.installer.resumed)
        self.assertNotIn('format', [e[0] for e in self.pad.events])

    def test_torn_update_needs_matching_auxiliary_partitions(self):
        self.damage_live_footer()
        path = self.pad.root / 'dev/disk/by-partlabel/vendor_boot_a'
        path.write_bytes(bytes(len(self.original['vendor_boot_a'])))
        self.reject_preflight('update', 'Live vendor_boot_a differ')
        path.write_bytes(self.original['vendor_boot_a'])
        self.start_ui(selected='update')
        self.confirm_ui('done')
        self.assertIn(('flash', 'boot_a'), self.pad.events)

    def test_corrupt_state_never_restarts_as_a_fresh_install(self):
        first = self.flow.installer(self.pad, 'install', 'android-macos', run=50, sizes=dict(android=64))
        self.flow.stop_after(first, 'format:macos_esp')
        self.pad.events.clear()
        path = self.backup.parent / 'state.json'
        saved = path.read_bytes()
        record = json.loads(saved)
        self.assertEqual(record['completed'], ['table:gpt'])
        for change in (dict(serial='OTHER'), dict(table={}), dict(table=dict(record['table'], guid='OTHER')),
                       dict(mode='update'), dict(esp=False), dict(keep_android_linux=True),
                       dict(debug_channel='false'), dict(layout='android-linux-macos'), dict(region=[]),
                       dict(completed='table:gpt')):
            with self.subTest(field=next(iter(change))):
                path.write_text(json.dumps(dict(record, **change)))
                self.reject_preflight('install', 'installation state')
        record['table']['parts'][-1]['guid'] = 'OTHER'
        path.write_text(json.dumps(record))
        self.reject_preflight('install', 'installation state')
        for data in (b'{', b'[]', b'null'):
            with self.subTest(data=data):
                path.write_bytes(data)
                self.reject_preflight('install', 'installation state')
        path.unlink()
        path.mkdir()
        self.reject_preflight('install', 'installation state')
        path.rmdir()
        path.write_bytes(saved)
        self.install_server('install', damaged=False)
        self.assertTrue(self.server.installer.resumed)
        self.assertNotIn('format', [e[0] for e in self.pad.events])

    def test_invalid_step_order_cannot_skip_boot_or_erase(self):
        first = self.flow.installer(self.pad, 'install', 'android-macos', run=50, sizes=dict(android=64))
        self.flow.stop_after(first, 'format:macos_esp')
        self.pad.events.clear()
        path = self.backup.parent / 'state.json'
        record = json.loads(path.read_bytes())
        prefix = ['table:gpt', 'format:macos_esp', 'erase:userdata', 'erase:metadata', 'flash:macos_nvram']
        env, assemble, files, boot = 'environment:macos_esp', 'assemble:macos', 'files:macos_esp', 'boot:boot_a'
        for steps in ([], prefix[1:], prefix[:2] + ['unknown'], prefix[:2] * 2, prefix[:2] + ['erase:metadata'],
                      prefix + [files], prefix + [assemble, files], prefix + [env, files, assemble],
                      prefix + [env, boot], prefix + [boot, boot]):
            with self.subTest(steps=steps):
                path.write_text(json.dumps(dict(record, completed=steps)))
                self.reject_preflight('install', 'installation state')

    def test_reinstall_journal_does_not_allow_gpt_step(self):
        first = self.flow.installer(self.pad, 'reinstall-macos', run=50)
        self.flow.stop_after(first, 'format:macos_esp')
        self.pad.events.clear()
        path = self.backup.parent / 'state.json'
        record = json.loads(path.read_bytes())
        self.assertEqual(record['completed'], [])
        path.write_text(json.dumps(dict(record, completed=['table:gpt'])))
        self.reject_preflight('reinstall-macos', 'installation state')

    def test_repeat_resume_after_boot_and_changed_region(self):
        first = self.flow.installer(self.pad, 'install', 'android-macos', run=50, sizes=dict(android=64))
        first.mark_boot = Mock(side_effect=sim.Stop)
        with self.assertRaises(sim.Stop), contextlib.redirect_stdout(self.flow.log):
            first.run()
        self.pad.events.clear()
        live = self.pad.root / 'dev/disk/by-partlabel/boot_a'
        completed = live.read_bytes()
        self.damage_live_footer()
        self.reject_preflight('install', 'Completed boot step')
        live.write_bytes(self.original['boot_a'])
        self.reject_preflight('install', 'Completed boot step')
        live.write_bytes(completed)
        second = self.flow.installer(self.pad, 'install', 'android-macos', region='en_GB', run=51)
        self.flow.stop_after(second, 'assemble:macos')
        steps = json.loads(self.pad.esp()[sim.tablet.STATE])['completed']
        self.assertEqual(steps[-2:], ['boot:boot_a', 'environment:macos_esp'])
        third = self.flow.installer(self.pad, 'install', 'android-macos', region='en_GB', run=52)
        self.flow.run_installer(third)
        self.assertTrue(third.resumed)
        self.assertFalse(any(e[0] in ('table', 'format', 'flash', 'erase') for e in self.pad.events))
        self.assertNotIn(sim.tablet.STATE, self.pad.esp())

    def test_esp_mount_and_unmount_failures_preserve_installed_backup(self):
        for operation in ('mount', 'umount'):
            with self.subTest(operation=operation):
                def fault(app):
                    run = app.channel.run

                    def fail(command, *args, **kwargs):
                        if operation == 'mount' and 'mount -t vfat -o ro' in command:
                            raise RuntimeError('cannot mount')
                        result = run(command, *args, **kwargs)
                        if operation == 'umount' and 'umount ' in command:
                            raise RuntimeError('cannot unmount')
                        return result

                    app.channel.run = fail

                self.reject_preflight('install', 'unreadable ESP|cannot unmount', fault=fault)

    def test_preformat_restart_needs_blank_matching_esp_and_usable_kernel(self):
        self.pad = self.new_pad('before-format')
        first = self.flow.installer(self.pad, 'install', 'android-macos', run=50, sizes=dict(android=64))
        self.flow.stop_after(first, 'table:gpt')
        self.pad.events.clear()
        part = self.pad.table.part('macos_esp')
        block = self.pad.root / f'dev/sda{part.number}'
        with block.open('wb') as disk:
            disk.seek(part.size - 1)
            disk.write(b'X')
        self.reject_preflight('install', 'unreadable ESP')
        with block.open('wb') as disk:
            disk.truncate(part.size - 1)
        self.reject_preflight('install', 'unreadable ESP')
        block.unlink()
        self.reject_preflight('install', 'No such file|unreadable ESP')
        with block.open('wb') as disk:
            disk.truncate(part.size)
        start = self.pad.root / f'sys/class/block/sda{part.number}/start'
        old = start.read_bytes()
        start.write_text('0')
        self.reject_preflight('install', 'Kernel partition differs')
        start.write_bytes(old)
        boot = self.pad.root / 'dev/disk/by-partlabel/boot_a'
        data = boot.read_bytes()
        boot.write_bytes(sim.host.make_v4_android_raw(b'').ljust(len(data), b'\0'))
        self.reject_preflight('install', 'Android kernel', layout='macos')
        boot.write_bytes(data)
        self.install_server('install', damaged=False)
        self.assertIn(('erase', 'userdata'), self.pad.events)

    def test_tablet_gpt_preflight_protects_existing_esp_and_log(self):
        for mode in ('install', 'reinstall-macos'):
            with self.subTest(mode=mode):
                before = self.pad.esp(), self.triplet(), asdict(self.pad.table)
                self.install_server(mode)
                self.assertEqual(self.pad.events, [])
                self.assertEqual((self.pad.esp(), self.triplet(), asdict(self.pad.table)), before)
        self.install_server('reinstall-macos', damaged=False)
        self.assertIn(b'STEP boot', self.pad.esp()[sim.tablet.LOG])

    def test_self_referencing_backup_header_stops_before_repartition(self):
        # #1283: the backup header has a valid CRC but points back to itself.
        # Only the diagnostic from this ordinary 512-byte-sector file reaches the fake tablet.
        disk = self.flow.dir / 'self-referencing-gpt'
        with disk.open('xb') as stream:
            stream.truncate(8 << 20)

        sgdisk(disk, '-o', '-n1:2048:4095', '-c1:userdata')
        self.assertIn('No problems found.', sgdisk(disk, '--verify'))
        slot = sim.main.boot_slot
        data = bytearray(disk.read_bytes())
        offset = len(data) - 512
        backup = slot.Header._make(slot.HEADER.unpack_from(data, offset))
        self.assertEqual((backup.lba, backup.other), (offset // 512, 1))
        backup = backup._replace(other=backup.lba)
        slot.HEADER.pack_into(data, offset, *backup)
        crc = slot.header_crc(data[offset:], backup.size)
        slot.HEADER.pack_into(data, offset, *backup._replace(crc=crc))
        disk.write_bytes(data)
        report = sgdisk(disk, '--verify')
        self.assertIn('alternate LBA pointer', report)
        self.assertEqual(disk.read_bytes(), data)

        self.pad = self.new_pad('self-reference')
        before = self.triplet()
        self.install_server('install', report=report)
        self.assertEqual(self.pad.events, [])
        self.assertEqual((self.pad.table, self.triplet()), (self.stock, before))

    def test_tablet_gpt_preflight_on_stock_and_interrupted_install(self):
        self.pad = self.new_pad('fresh')
        self.install_server('install')
        self.assertEqual(self.pad.events, [])
        self.assertEqual(self.pad.table, self.stock)
        first = self.flow.installer(self.pad, 'install', 'android-macos', sizes=dict(android=64))
        self.flow.stop_after(first, 'format:macos_esp')
        self.pad.events.clear()
        before = self.pad.esp()
        state = json.loads(before[sim.tablet.STATE])
        self.assertNotIn('erase:userdata', state['completed'])
        self.install_server('install')
        self.assertEqual(self.pad.events, [])
        self.assertEqual(self.pad.esp(), before)

    def start_ui(self, fault=None, selected='restore-android'):
        self.sent, self.power = [], []

        def make(mode, **kw):
            self.attempt += 1
            app = self.flow.installer(self.pad, mode, run=self.attempt, **kw)
            if kw.get('events') and fault:
                fault(app)
            return app

        self.server = sim.setup.Server(lambda line: self.sent.append(json.loads(line)), installer=make,
                                       mark=lambda: None, reboot=self.power.append, release=sim.MACOS)
        self.server.online = lambda: True
        self.server.start()
        self.assertIn(selected, self.sent[-1]['modes'])
        self.server.handle(dict(action='mode', value=selected))
        if selected == 'restore-android':
            self.assertEqual(self.sent[-1]['erase'], ['all'])

    def confirm_ui(self, screen):
        self.server.handle(dict(action='confirm'))
        self.server.worker.join(30)
        self.assertFalse(self.server.worker.is_alive())
        self.assertEqual(self.sent[-1]['screen'], screen, self.sent[-1])
        if screen == 'error':
            self.assertIsNone(self.sent[-1]['log'])
            self.assertIn('ERROR ', self.server.log.text())
        return self.server.installer.channel.commands

    def check_mounts(self, commands):
        mounts = [cmd for cmd in commands if 'mount ' in cmd and 'umount ' not in cmd]
        self.assertTrue(all('-o ro ' in cmd and '-w ' not in cmd and '-o rw' not in cmd for cmd in mounts), mounts)

    def test_ui_rejects_without_writing_logs_then_restores(self):
        self.start_ui()
        before = self.pad.esp(), self.triplet(), asdict(self.pad.table)
        a, b = (sim.BOOT_PARTN[name] for name in ('boot_a', 'boot_b'))

        def refused(reason):
            commands = self.confirm_ui('error')
            self.assertIn(reason, self.sent[-1]['detail'])
            self.assertFalse(any('--setrw' in cmd for cmd in commands))
            self.check_mounts(commands)
            self.assertEqual(self.pad.events, [])
            self.server.handle(dict(action='back'))
            self.assertEqual(self.sent[-1]['screen'], 'confirm')

        self.pad.power(1, False)
        refused('Battery')
        self.pad.power(80, False)
        with patch.dict(sim.BOOT_FLAGS, {a: sim.BOOT_FLAGS[b], b: sim.BOOT_FLAGS[a]}):
            refused('Only active slot A')
        table = self.backup / 'table.txt'
        saved = table.read_bytes()
        table.write_bytes(saved + b' ')
        refused('GPT backup differs')
        table.write_bytes(saved)
        self.assertEqual((self.pad.esp(), self.triplet(), asdict(self.pad.table)), before)
        commands = self.confirm_ui('done')
        self.server.handle(dict(action='reboot'))
        self.assertEqual(self.power, ['reboot'])
        self.check_mounts(commands)
        self.assertEqual(commands[-1], 'blockdev --setro ' + sim.CFG['disk'])
        self.assertEqual(self.triplet(), self.original)
        self.assertEqual(self.pad.table, self.stock)

    def test_ui_after_gpt_error_never_remounts_old_esp(self):
        def fault(app):
            run = app.channel.run

            def reject(command, *args, **kw):
                if command.startswith('sgdisk --verify ') and self.pad.table == self.stock:
                    return 'GPT verification error'
                return run(command, *args, **kw)

            app.channel.run = reject

        self.start_ui(fault)
        commands = self.confirm_ui('error')
        self.assertIn('GPT verification failed', self.sent[-1]['detail'])
        self.assertEqual(self.pad.events, [('flash', name) for name in ORDER] + [('table', 'gpt')])
        self.server.handle(dict(action='poweroff'))
        self.assertEqual(self.power, ['poweroff'])
        self.check_mounts(commands)
        self.assertEqual(commands[-1], 'blockdev --setro ' + sim.CFG['disk'])
        write = next(i for i, cmd in enumerate(commands) if cmd.startswith('sgdisk --set-alignment'))
        self.assertFalse(any('mount ' in cmd for cmd in commands[write:]))

    def test_stale_kernel_mapping_blocks_both_discards(self):
        installed = self.pad.table
        for name in ('userdata', 'metadata'):
            part = self.stock.part(name)
            node = self.pad.root / f'sys/class/block/sda{part.number}'
            for field in ('start', 'size', 'PARTNAME', 'PARTN', 'DEVNAME'):
                with self.subTest(target=name, field=field):
                    self.pad.table = installed
                    self.pad.sysfs()
                    self.pad.events.clear()
                    app = self.restore()
                    write = app.write_table

                    def stale(*args):
                        write(*args)
                        if field in ('start', 'size'):
                            (node / field).write_text('1\n')
                        else:
                            uevent = node / 'uevent'
                            uevent.write_text(uevent.read_text().replace(field + '=', field + '=other'))

                    app.write_table = stale
                    with self.assertRaisesRegex(ValueError, name), contextlib.redirect_stdout(self.flow.log):
                        app.run()
                    self.assertEqual(self.pad.events, [('flash', n) for n in ORDER] + [('table', 'gpt')])
                    self.assertEqual(app.channel.commands[-1], 'blockdev --setro ' + sim.CFG['disk'])

    def test_erase_uses_verified_internal_nodes_with_duplicate_labels(self):
        app = self.restore()
        write = app.write_table

        def duplicate(*args):
            write(*args)
            for name in ('userdata', 'metadata'):
                node = self.pad.root / 'sys/class/block' / ('external-' + name)
                node.mkdir()
                (node / 'uevent').write_text(f'DEVNAME=sdb1\nPARTNAME={name}\n')

        app.write_table = duplicate
        self.flow.run_installer(app)
        self.assertEqual([c for c in app.channel.commands if c.startswith('blkdiscard ')],
                         ['blkdiscard /dev/sda' + str(self.stock.part(n).number) for n in ('userdata', 'metadata')])
        self.assertEqual(self.pad.events[-3:], [('erase', 'userdata'), ('erase', 'metadata'), ('reboot',)])

    def test_rejects_inconsistent_saved_disk_before_boot(self):
        record = json.loads(self.record.read_bytes())
        for saved in (replace(self.stock, guid='AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA'),
                      replace(self.stock, sectors=self.stock.sectors + 1, last=self.stock.last + 1)):
            with self.subTest(guid=saved.guid, sectors=saved.sectors):
                data = sim.host.captured(saved).encode()
                (self.backup / 'table.txt').write_bytes(data)
                self.record.write_text(json.dumps(dict(record, table_sha256=digest(data))))
                self.assert_refused(ValueError, 'disk identity or geometry')

    def test_mixed_gpt_diagnostics_before_boot(self):
        run = sim.FakeShell.run

        def verify(shell, command, *args, **kw):
            if command.startswith('sgdisk --verify '):
                return diagnostic + '\nNo problems found. 1230 free sectors available.'
            return run(shell, command, *args, **kw)

        with patch.object(sim.FakeShell, 'run', verify):
            for diagnostic in ('Main header: ERROR', 'Warning! One or more CRCs do not match.',
                               'Caution: Found protective or hybrid MBR and corrupt GPT.'):
                with self.subTest(diagnostic=diagnostic):
                    self.assert_refused(ValueError, 'GPT verification failed')
            diagnostic = "Caution: Partition 1 doesn't begin on a 2048-sector boundary."
            self.check_restored()

    def test_bad_gpt_verification_stops_before_erase(self):
        app = self.restore()
        run = app.channel.run

        def reject_verify(command, *args, **kwargs):
            if command.startswith('sgdisk --verify ') and self.pad.table == self.stock:
                return 'Main header: ERROR\nNo problems found. 1230 free sectors available.'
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

        self.pad.events.clear()
        retry = self.restore()
        with self.assertRaisesRegex(ValueError, 'no longer present'), contextlib.redirect_stdout(self.flow.log):
            retry.run()
        self.assertEqual(self.pad.events, [])
        self.assertFalse(any('--setrw' in c or 'mount ' in c for c in retry.channel.commands))


if __name__ == '__main__':
    unittest.main()
