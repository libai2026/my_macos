#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the headless UI against synthetic device reports, without a tablet."""
import json
from pathlib import Path
import runpy
import subprocess
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / 'upstream'
UI = ROOT / 'boot/installer/ui'
VERSION = (ROOT / 'VERSION').read_text().strip()
MACOS = runpy.run_path(str(ROOT / 'image/macos_release.py'))['release']()['macos']


def preview(build, output):
    output.mkdir(parents=True, exist_ok=True)
    samples = [json.loads(line) for line in (UI / 'samples.jsonl').read_text().splitlines() if line.strip()]
    for lang, heading in [('zh', 'macOS 安装'), ('en', 'macOS Installer')]:
        events = []
        for installed in (False, True):
            sample = next(s for s in samples if s['screen'] == 'welcome'
                          and bool(s['installed']) == installed and not s['change'])
            state = 'maintenance' if installed else 'welcome'
            for model in ('OPD2413', 'OPD2415', 'OPD2409'):
                device = dict(sample['device'], model=model, ram_gb=12, disk_gb=256,
                              systems=['android', 'macos'] if installed else ['android'])
                current = dict(sample['installed'], layout='android-macos') if installed else None
                events.extend([dict(sample, device=device, installed=current, version=VERSION, macos=MACOS),
                               {'wait': 300}, {'tap': heading}, {'tap': model}, {'tap': '12 GB · 256 GB'}])
                if model == 'OPD2409':
                    events.append({'shot': str(build / f'{state}-{lang}.ppm')})
        # The upstream host frontend exits 3 if an exact label is missing.
        subprocess.run([build / 'host/erhai-installer-ui', '--headless', '--lang', lang,
                        '--font', build / 'inputs/NotoSansCJKsc-Regular.otf'],
                       input=''.join(json.dumps(event, ensure_ascii=False) + '\n' for event in events),
                       text=True, check=True)
        for state in ('welcome', 'maintenance'):
            with Image.open(build / f'{state}-{lang}.ppm') as image:
                dark, light = image.convert('L').getextrema()
                if image.size != (3392, 2400) or dark == light:
                    raise ValueError(f'Empty or unexpected {state} frame')
                image.save(output / f'simulated-OPD2409-{state}-{lang}.png')
    print('Verified 3 model labels × 2 screens × 2 languages using simulated inputs.')


if __name__ == '__main__':
    preview(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
