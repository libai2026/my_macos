#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Preload pinned UI inputs and optional Ubuntu installer packages on CI."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tomllib


def download(url, partial):
    args = ['curl', '--fail', '--show-error', '--silent', '--location',
            '--proto', '=https', '--retry', '3', '--retry-max-time', '120',
            '--max-time', '90', '--output', partial, '--']
    try:
        subprocess.run([*args, url], check=True)
    except subprocess.CalledProcessError:
        for base in ('https://ports.ubuntu.com/ubuntu-ports/pool/', 'https://archive.ubuntu.com/ubuntu/pool/'):
            if url.startswith(base):
                mirror = 'https://mirror.csclub.uwaterloo.ca/' + url.split('/', 3)[3]
                print(f'Retrying {partial.stem} from the Waterloo mirror', file=sys.stderr)
                partial.unlink(missing_ok=True)
                subprocess.run([*args, mirror], check=True)
                return
        raise


def fetch(lock, output, installer=None):
    output.mkdir(parents=True, exist_ok=True)
    pins = [lock['lvgl'], *lock['cjson'], *lock['font'], *lock['deb']]
    if installer is not None:
        pins.extend([*installer['deb'], *installer['build'], *installer['tool']])
    verified = {}
    for pin in pins:
        name = pin['filename']
        if not name or Path(name).name != name or name == '..':
            raise ValueError('Invalid input filename')
        if name in verified:
            if verified[name] != pin['sha256']:
                raise ValueError(f'Conflicting digests for {name}')
            continue
        target = output / name
        partial = output / (name + '.part')
        try:
            download(pin['url'], partial)
            with partial.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != pin['sha256']:
                    raise ValueError(f'Unexpected digest for {name}')
            partial.replace(target)
            verified[name] = pin['sha256']
        finally:
            partial.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--installer', action='store_true', help='also fetch pinned Ubuntu installer packages')
    args = parser.parse_args()
    pins = Path(__file__).resolve().parents[1] / 'upstream/pins'
    installer = tomllib.loads((pins / 'installer.lock.toml').read_text()) if args.installer else None
    fetch(tomllib.loads((pins / 'installer-ui.lock.toml').read_text()), args.output, installer)
