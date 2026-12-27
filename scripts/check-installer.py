#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Round-trip the runner's own installer through the URL and checks used on first install."""
import functools
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

UPSTREAM = Path(__file__).resolve().parents[1] / 'upstream'
sys.path.insert(0, str(UPSTREAM / 'tests/installer'))
from test_network import ASSEMBLY, SELF_IMAGE  # noqa: E402


def check(build, metadata, port):
    version = (UPSTREAM / 'VERSION').read_text().strip()
    esp = build / 'esp'
    own = json.loads(metadata.read_text())
    route = f'v{version}/installer.img'
    if own['version'] != version or own['url'] != f'http://127.0.0.1:{port}/{route}':
        raise ValueError('Expected the CI build to use its own loopback release directory')
    os.environ['no_proxy'] = os.environ['NO_PROXY'] = '127.0.0.1'
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        hosted = work / 'mirror' / route
        hosted.parent.mkdir(parents=True)
        hosted.symlink_to(build / 'installer.img')
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=work / 'mirror')
        output = work / 'verified'

        def validator(cmdline):
            return [sys.executable, '-c', SELF_IMAGE, metadata, cmdline, UPSTREAM / 'boot/installer/erhai-self-image']

        def verify(image):
            tool = validator(esp / 'cmdline')
            subprocess.run([*tool, output, '--from', image], check=True)
            subprocess.run([*tool, output], check=True)

        with http.server.ThreadingHTTPServer(('127.0.0.1', port), handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                progress = ASSEMBLY['Progress'](None, 'check', hosted.stat().st_size)
                ASSEMBLY['download'](own['url'], work / 'installer.img', progress, verify)
            finally:
                server.shutdown()
                thread.join()
        for name in ('Image', 'initramfs.img', 'erhai.dtb', 'cmdline'):
            if (output / name).read_bytes() != (esp / name).read_bytes():
                raise ValueError(f'Unexpected ESP contents for {name}')

        # Model another build of this version by changing only the expected initramfs digest.
        other = work / 'other-cmdline'
        words = (esp / 'cmdline').read_text().split()
        other.write_text(' '.join('erhai.initrd_sha256=' + '0' * 64 if word.startswith('erhai.initrd_sha256=')
                                  else word for word in words))
        rejected = work / 'rejected'
        run = subprocess.run([*validator(other), rejected, '--from', work / 'installer.img'],
                             text=True, capture_output=True)
        if run.returncode == 0 or 'initramfs.img differs' not in run.stderr or rejected.exists():
            raise ValueError(f'Mismatched build was not rejected as expected: {run.stderr}')
    print('Verified all four boot files from the matching installer and rejected a different initramfs.')


if __name__ == '__main__':
    check(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int(sys.argv[3]))
