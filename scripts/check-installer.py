#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Round-trip the runner's own installer through the URL and checks used on first install."""
import functools
import http.server
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import threading

UPSTREAM = Path(__file__).resolve().parents[1] / 'upstream'
sys.path.insert(0, str(UPSTREAM / 'tests/installer'))
from test_network import ASSEMBLY, SELF_IMAGE  # noqa: E402


def check_ramoops(dtb):
    """Read the built reservation independently of the boot image writer."""
    board = runpy.run_path(str(UPSTREAM / 'tools/board.py'))['CONFIG']
    expected = board['boot']['firmware']['ramoops_base']
    nodes = runpy.run_path(str(UPSTREAM / 'tools/erhai-memory.py'))['nodes']
    props, _ = nodes(dtb)
    regions = [p.get('reg', b'') for path, p in props.items()
               if path.startswith('/reserved-memory/ramoops@') and path.count('/') == 2]
    if len(regions) != 1 or len(regions[0]) != 16:
        raise ValueError('Expected one ramoops reservation with a 64-bit address and size')
    reg = regions[0]
    if int.from_bytes(reg[:8], 'big') != expected or not int.from_bytes(reg[8:], 'big'):
        raise ValueError(f'Expected a nonempty ramoops reservation at {expected:#x}')
    print(f'Verified installer ramoops at {expected:#x}.')


def check(build, metadata, port, release_dir=None):
    version = (UPSTREAM / 'VERSION').read_text().strip()
    esp = build / 'esp'
    own = json.loads(metadata.read_text())
    route = f'v{version}/installer.img'
    if own['version'] != version or own['url'] != f'http://127.0.0.1:{port}/{route}':
        raise ValueError('Expected the CI build to use its own loopback release directory')
    if release_dir is not None:
        release = json.loads((release_dir / 'release.json').read_text())
        if release['version'] != version or release['assets'] != own['url'].rsplit('/', 1)[0]:
            raise ValueError('Archive source differs from the installer release directory')
        check_ramoops((esp / 'erhai.dtb').read_bytes())
        sums = release_dir / 'prebuilt.sha256'
    os.environ['no_proxy'] = os.environ['NO_PROXY'] = '127.0.0.1'
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        hosted = work / 'mirror' / route
        hosted.parent.mkdir(parents=True)
        hosted.symlink_to(build / 'installer.img')
        if release_dir is not None:
            # Populate the runner-only mirror from the pinned upstream release.
            ASSEMBLY['fetch_prebuilt'](None, sums, hosted.parent)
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
                total = sum(p.stat().st_size for p in hosted.parent.iterdir())
                progress = ASSEMBLY['Progress'](None, 'check', total)
                ASSEMBLY['download'](own['url'], work / 'installer.img', progress, verify)
                if release_dir is not None:
                    cache = work / 'cache'
                    ASSEMBLY['fetch_prebuilt'](release['assets'], sums, cache, progress)
                    names = set(ASSEMBLY['PREBUILT']['ARCHIVE_NAMES'].values())
                    if {p.name for p in cache.iterdir()} != names or progress.done != total:
                        raise ValueError('Incomplete archive preflight or wrong transfer size')
                    print(f'Verified {len(names)} release archives via the embedded URL and checksum list.')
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
    build, metadata, port, *release = sys.argv[1:]
    check(Path(build).resolve(), Path(metadata).resolve(), int(port), *map(Path, release))
