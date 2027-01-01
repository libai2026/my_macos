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
    host = next(s for s in samples if s['screen'] == 'host_busy')
    wifi = next(s for s in samples if s['screen'] == 'wifi' and not s['connecting'])
    confirm = next(s for s in samples if s['screen'] == 'confirm' and s['mode'] == 'install')
    layouts = next(s for s in samples if s['screen'] == 'layouts')
    dual = dict(layouts, disk_gb=256, selected='android-macos',
                options=[dict(id='android-macos', parts=[['android', 16, 16], ['macos', 201, 64]])])
    for lang, heading in [('zh', 'macOS 安装'), ('en', 'macOS Installer')]:
        restart = '重启' if lang == 'zh' else 'Restart'
        busy = '正在重启…' if lang == 'zh' else 'Restarting…'
        back = '返回' if lang == 'zh' else 'Back'
        events = []
        for installed in (False, True):
            sample = next(s for s in samples if s['screen'] == 'welcome'
                          and bool(s['installed']) == installed and not s['change'] and not s.get('update_check')
                          and (not installed or s['installed']['finished']))
            state = 'maintenance' if installed else 'welcome'
            for model in ('OPD2413', 'OPD2415', 'OPD2409'):
                device = dict(sample['device'], model=model, ram_gb=12, disk_gb=256,
                              systems=['android', 'macos'] if installed else ['android'])
                current = dict(sample['installed'], layout='android-macos') if installed else None
                events.extend([dict(sample, device=device, installed=current, version=VERSION, macos=MACOS),
                               {'wait': 300}, {'tap': heading}, {'tap': model}, {'tap': '12 GB · 256 GB'}])
                if model == 'OPD2409':
                    events.append({'shot': str(build / f'{state}-{lang}.ppm')})
                    if installed:
                        events.append({'tap': '检查新版本' if lang == 'zh' else 'Check for update'})
                    events.extend([{'tap': restart}, {'tap': busy}])
        events.extend([wifi, {'tap': back}, confirm, {'tap': back}])
        # Tap 6 and 4 on the numeric keypad, then check both labels and the outgoing action.
        events.extend([dual, {'tap': '调整大小' if lang == 'zh' else 'Adjust sizes'},
                       {'tap': [2140, 1477]}, {'tap': [1260, 1477]}, {'tap': '64 GB'}, {'tap': '153 GB'},
                       {'wait': 300}, {'shot': str(build / f'sizes-{lang}.ppm')},
                       {'tap': '继续' if lang == 'zh' else 'Continue'}])
        title = '电脑正在操作这台平板' if lang == 'zh' else 'A computer is working on this tablet'
        events.extend([host, {'wait': 300}, {'tap': title}, {'shot': str(build / f'host-{lang}.ppm')}])
        command = [build / 'host/erhai-installer-ui', '--headless', '--lang', lang,
                   '--font', build / 'inputs/NotoSansCJKsc-Regular.otf']
        run = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=True,
                             input=''.join(json.dumps(event, ensure_ascii=False) + '\n' for event in events))
        actions = [json.loads(line) for line in run.stdout.splitlines()]
        if actions != [{'action': 'reboot'}, {'action': 'check_update'}, {'action': 'reboot'},
                       dict(action='back'), dict(action='back'),
                       dict(action='layout', id='android-macos', region=dual['region'], sizes={'android': 64})]:
            raise ValueError(f'Unexpected {lang} installer actions: {actions}')
        # The headless frontend exits 3 when it cannot find an exact label.
        blocked = ('重试', '关机', restart) if lang == 'zh' else ('Try again', 'Power off', restart)
        absent = [(host, label) for label in blocked]
        absent.extend((dict(page, can_back=False), back) for page in (wifi, confirm))
        for page, label in absent:
            probe = json.dumps(page) + '\n' + json.dumps({'tap': label}, ensure_ascii=False) + '\n'
            result = subprocess.run(command, input=probe, text=True, capture_output=True)
            if result.returncode != 3 or f'no label "{label}"' not in result.stderr:
                raise RuntimeError(f"Expected no {label!r} on {page['screen']}: {result.stderr}")
        for state in ('welcome', 'maintenance', 'sizes', 'host'):
            with Image.open(build / f'{state}-{lang}.ppm') as image:
                dark, light = image.convert('L').getextrema()
                if image.size != (3392, 2400) or dark == light:
                    raise ValueError(f'Empty or unexpected {state} frame')
                image.save(output / f'simulated-OPD2409-{state}-{lang}.png')
    print('Verified 3 model labels, restart feedback, retry navigation, 64/153 GiB sizing and the USB notice in both languages.')


if __name__ == '__main__':
    preview(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
