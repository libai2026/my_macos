# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the hosted delivery check using a small, synthetic upstream boot fixture."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'upstream/tests/installer'))
import test_network  # noqa: E402


class InstallerDelivery(unittest.TestCase):
    def test_matching_build_and_wrong_source(self):
        fixture = test_network.SelfImage()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        esp = fixture.dir / 'esp'
        esp.mkdir()
        for name, data in fixture.files.items():
            (esp / name).write_bytes(data)
        (esp / 'cmdline').write_text(fixture.line + '\n')
        version = (ROOT / 'upstream/VERSION').read_text().strip()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        meta = fixture.dir / 'meta.json'
        own = json.loads(meta.read_text())
        command = [sys.executable, ROOT / 'scripts/check-installer.py', fixture.dir, meta, str(port)]
        for base in (f'http://127.0.0.1:{port}', 'https://release.example'):
            own.update(version=version, url=f'{base}/v{version}/installer.img')
            meta.write_text(json.dumps(own))
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            if base.startswith('https:'):
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('loopback release directory', result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('rejected a different initramfs', result.stdout)
                (fixture.dir / 'release.json').write_text(json.dumps(dict(version=version, assets=base)))
                result = subprocess.run([*command, fixture.dir], capture_output=True, text=True, timeout=30)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Archive source differs', result.stderr)
