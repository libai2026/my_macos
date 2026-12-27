# SPDX-License-Identifier: GPL-2.0-only
import subprocess
import tempfile
import unittest
from pathlib import Path

SCOPE = Path(__file__).resolve().parents[1] / 'scripts/ci-scope'


class Scope(unittest.TestCase):
    def test_manual_and_pull_request(self):
        for mode in ('check', 'preview', 'installer'):
            self.assertEqual(subprocess.check_output([SCOPE, 'workflow_dispatch', mode], text=True).strip(), mode)
        self.assertEqual(subprocess.check_output([SCOPE, 'pull_request'], text=True).strip(), 'check')

    def test_push_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                return subprocess.check_output(['git', '-c', 'user.email=test@example.org', '-c',
                                                'user.name=Test', *args], cwd=tmp, text=True).strip()

            def mode(before):
                return subprocess.check_output([SCOPE, 'push', '', before], cwd=tmp, text=True).strip()

            git('init', '-q')
            git('commit', '--allow-empty', '-qm', 'base')
            initial = git('rev-parse', 'HEAD')
            for path, want in [('tests/test.py', 'check'), ('scripts/preview-installer.py', 'preview'),
                               ('patches/model.patch', 'installer'), ('scripts/fetch-ui-inputs.py', 'installer'),
                               ('scripts/check-installer.py', 'installer'), ('scripts/pad-status', 'check')]:
                before = git('rev-parse', 'HEAD')
                file = Path(tmp) / path
                file.parent.mkdir(exist_ok=True)
                file.touch()
                git('add', path)
                git('commit', '-qm', path)
                self.assertEqual(mode(before), want)
            self.assertEqual(mode(initial), 'installer')
            self.assertEqual(mode('0' * 40), 'installer')
            git('rm', '-q', 'patches/model.patch')
            git('commit', '-qm', 'remove patch')
            self.assertEqual(mode('HEAD^'), 'installer')
