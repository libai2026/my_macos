#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Preload the pinned UI inputs on CI, retrying transient HTTP failures."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tomllib


def fetch(lock, output):
    output.mkdir(parents=True, exist_ok=True)
    for pin in (lock['lvgl'], *lock['cjson'], *lock['font'], *lock['deb']):
        name = pin['filename']
        if not name or Path(name).name != name or name == '..':
            raise ValueError('Invalid input filename')
        target = output / name
        partial = output / (name + '.part')
        subprocess.run(['curl', '--fail', '--show-error', '--silent', '--location',
                        '--proto', '=https', '--retry', '3', '--retry-max-time', '120',
                        '--max-time', '90', '--output', partial, '--', pin['url']], check=True)
        with partial.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != pin['sha256']:
                raise ValueError(f'Unexpected digest for {name}')
        partial.replace(target)


if __name__ == '__main__':
    pins = Path(__file__).resolve().parents[1] / 'upstream/pins/installer-ui.lock.toml'
    fetch(tomllib.loads(pins.read_text()), Path(sys.argv[1]))
