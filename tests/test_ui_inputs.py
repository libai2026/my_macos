# SPDX-License-Identifier: GPL-2.0-only
import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

fetch = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/fetch-ui-inputs.py'))['fetch']


class Inputs(unittest.TestCase):
    def test_only_verified_downloads_replace_inputs(self):
        lock = dict(lvgl=dict(filename='sample.h', url='https://example.org/header',
                             sha256=hashlib.sha256(b'good').hexdigest()), cjson=[], font=[], deb=[])

        def download(args, check):
            self.assertTrue(check)
            self.assertIn('--retry', args)
            Path(args[args.index('--output') + 1]).write_bytes(body)

        with tempfile.TemporaryDirectory() as tmp, patch('subprocess.run', download):
            body = b'good'
            fetch(lock, Path(tmp))
            body = b'bad'
            with self.assertRaisesRegex(ValueError, 'digest'):
                fetch(lock, Path(tmp))
            self.assertEqual((Path(tmp) / 'sample.h').read_bytes(), b'good')

    def test_installer_falls_back_only_for_ubuntu_pool_download_failures(self):
        body = b'verified'

        def pin(name, url):
            return dict(filename=name, url=url, sha256=hashlib.sha256(body).hexdigest())

        shared = pin('shared.deb', 'https://ports.ubuntu.com/ubuntu-ports/pool/main/shared.deb')
        ui = dict(lvgl=pin('ui.zip', 'https://example.org/ui.zip'), cjson=[], font=[], deb=[shared])
        installer = dict(deb=[pin('busybox.deb', 'https://ports.ubuntu.com/ubuntu-ports/pool/main/busybox.deb')],
                         build=[shared], tool=[pin('tool.deb', 'https://archive.ubuntu.com/ubuntu/pool/main/tool.deb')])
        calls = []

        def download(args, check):
            calls.append(args[-1])
            self.assertTrue(check)
            self.assertEqual(args[args.index('--proto') + 1], '=https')
            partial = Path(args[args.index('--output') + 1])
            if args[-1] in (installer['deb'][0]['url'], installer['tool'][0]['url']):
                partial.write_bytes(b'truncated')
                raise subprocess.CalledProcessError(22, args)
            partial.write_bytes(body)

        with tempfile.TemporaryDirectory() as tmp, patch('subprocess.run', download):
            root = Path(tmp)
            fetch(ui, root, installer)
            self.assertEqual(calls, [ui['lvgl']['url'], shared['url'], installer['deb'][0]['url'],
                                     'https://mirror.csclub.uwaterloo.ca/ubuntu-ports/pool/main/busybox.deb',
                                     installer['tool'][0]['url'],
                                     'https://mirror.csclub.uwaterloo.ca/ubuntu/pool/main/tool.deb'])
            self.assertEqual((root / 'busybox.deb').read_bytes(), body)
            self.assertFalse(list(root.glob('*.part')))

    def test_installer_rejects_mismatches_and_unrelated_hosts(self):
        for host, failures, error in [('ports.ubuntu.com', 0, ValueError),
                                      ('ports.ubuntu.com', 1, ValueError),
                                      ('ports.ubuntu.com', 2, subprocess.CalledProcessError),
                                      ('ports.ubuntu.com.example.org', 1, subprocess.CalledProcessError)]:
            with self.subTest(host=host, failures=failures), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'package.deb').write_bytes(b'previous')
                pin = dict(filename='package.deb', url=f'https://{host}/ubuntu-ports/pool/main/package.deb',
                           sha256=hashlib.sha256(b'pinned').hexdigest())
                calls = []

                def download(args, check):
                    calls.append(args[-1])
                    Path(args[args.index('--output') + 1]).write_bytes(b'bad')
                    if len(calls) <= failures:
                        raise subprocess.CalledProcessError(22, args)

                with patch('subprocess.run', download), self.assertRaises(error):
                    fetch(dict(lvgl=pin, cjson=[], font=[], deb=[]), root)
                self.assertEqual(len(calls), failures + int(error is ValueError))
                self.assertEqual((root / 'package.deb').read_bytes(), b'previous')
                self.assertFalse(list(root.glob('*.part')))

    def test_conflicting_installer_pin_does_not_override_ui_input(self):
        ui_pin = dict(filename='shared.deb', url='https://example.org/shared.deb',
                      sha256=hashlib.sha256(b'ui').hexdigest())
        conflict = dict(ui_pin, sha256=hashlib.sha256(b'other').hexdigest())

        def download(args, check):
            Path(args[args.index('--output') + 1]).write_bytes(b'ui')

        with tempfile.TemporaryDirectory() as tmp, patch('subprocess.run', side_effect=download) as run:
            with self.assertRaisesRegex(ValueError, 'Conflicting digests'):
                fetch(dict(lvgl=ui_pin, cjson=[], font=[], deb=[]), Path(tmp),
                      dict(deb=[], build=[conflict], tool=[]))
            run.assert_called_once()
            self.assertEqual((Path(tmp) / 'shared.deb').read_bytes(), b'ui')
