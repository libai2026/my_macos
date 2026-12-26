# SPDX-License-Identifier: GPL-2.0-only
"""Verify local and hosted patch handling using two disposable Git repositories."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class Patches(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'scripts').mkdir()
        (self.root / 'patches').mkdir()
        self.script = self.root / 'scripts/apply-patches'
        shutil.copy(Path(__file__).resolve().parents[1] / 'scripts/apply-patches', self.script)
        self.git('init', '-q')
        self.git('init', '-q', 'upstream')
        self.source = self.root / 'upstream/example'
        self.source.write_text('original\n')
        self.git('-C', 'upstream', 'add', 'example')
        self.git('-C', 'upstream', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.org',
                 'commit', '-qm', 'base')
        sha = self.git('-C', 'upstream', 'rev-parse', 'HEAD').strip()
        self.git('update-index', '--add', '--cacheinfo', f'160000,{sha},upstream')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True)

    def patch(self, name, old, new):
        (self.root / 'patches' / name).write_text(
            f'--- a/example\n+++ b/example\n@@ -1 +1 @@\n-{old}\n+{new}\n')

    def apply(self):
        return subprocess.run([self.script], cwd=self.root, capture_output=True, text=True)

    def test_order_and_staging(self):
        self.assertEqual(self.apply().returncode, 0)
        self.patch('0002.patch', 'first', 'second')
        self.patch('0001.patch', 'original', 'first')
        run = self.apply()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.source.read_text(), 'second\n')
        self.assertEqual(self.git('-C', 'upstream', 'diff'), '')
        self.assertIn('+second', self.git('-C', 'upstream', 'diff', '--cached'))

    def test_bad_patch_and_local_edits(self):
        self.patch('0001.patch', 'different', 'change')
        self.assertNotEqual(self.apply().returncode, 0)
        self.assertEqual(self.source.read_text(), 'original\n')
        self.source.write_text('different\n')
        self.assertNotEqual(self.apply().returncode, 0)
        self.assertEqual(self.source.read_text(), 'different\n')


if __name__ == '__main__':
    unittest.main()
