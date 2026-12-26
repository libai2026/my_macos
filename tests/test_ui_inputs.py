# SPDX-License-Identifier: GPL-2.0-only
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


class Inputs(unittest.TestCase):
    def test_only_verified_downloads_replace_inputs(self):
        fetch = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/fetch-ui-inputs.py'))['fetch']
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
