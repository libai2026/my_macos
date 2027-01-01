#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Copy a local OPD2409 installer backup into a new private directory. No device access."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'upstream/tools/installer'))
import layout  # noqa: E402
from main import Installer, TRIPLET  # noqa: E402

SOURCES = ('current-stock-layout', 'host-archive', 'erhai-switch-android-archive')
# v1.1.0 tools/installer/layout.py. These are archival only, never restore targets.
BOOTLOADER = ('abl_a', 'abl_b', 'engineering_cdt_a', 'engineering_cdt_b')


class Verified(NamedTuple):
    manifest_digest: bytes
    images: dict[str, str]
    unlisted: set[str]


class BackupError(ValueError):
    """Only these fixed messages are safe to print without exposing identifiers."""


def require(ok, message):
    if not ok:
        raise BackupError(message)


def regular(path):
    require(stat.S_ISREG(path.lstat().st_mode), '需要普通文件，不能使用链接')
    return path


def bootloader_files(folder, entries):
    require(isinstance(entries, dict) and entries.keys() <= set(BOOTLOADER), '引导分区记录不符')
    directory = folder / 'bootloader'
    try:
        mode = directory.lstat().st_mode
    except FileNotFoundError:
        require(not entries, '缺少引导分区备份目录')
        return {}
    require(stat.S_ISDIR(mode), '引导分区备份须为目录，不能使用链接')
    # TabletInstaller.keep_bootloader can add images to an old ESP without changing backup.json.
    present = {p.name for p in directory.iterdir()}
    files = {}
    for name in BOOTLOADER:
        filename = name + '.img'
        if filename not in present and name not in entries:
            continue
        path = regular(directory / filename)
        with path.open('rb') as stream:
            size = os.fstat(stream.fileno()).st_size
            require(size > 0, '引导分区备份为空')
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        if name in entries:
            entry = entries[name]
            require(isinstance(entry, dict) and type(entry.get('bytes')) is int and
                    entry['bytes'] == size and entry.get('sha256') == digest, '引导分区长度或摘要不符')
        files[name] = digest
    return files


def check(folder, manifest='backup.json'):
    require(stat.S_ISDIR(folder.lstat().st_mode) and stat.S_ISDIR((folder / 'android').lstat().st_mode),
            '需要备份目录和 android 子目录，不能使用链接')
    raw = regular(folder / manifest).read_bytes()
    record = json.loads(raw)
    require(isinstance(record, dict) and record.get('android_source') in SOURCES and
            isinstance(record.get('serial'), str) and record['serial'].strip(), '备份来源或设备记录缺失')
    for name, key in [('table.txt', 'table_sha256'), ('gpt.bin', 'gpt_sha256')]:
        data = regular(folder / name).read_bytes()
        require(data and hashlib.sha256(data).hexdigest() == record[key], name + ' 摘要不符')
        if name == 'table.txt':
            saved = layout.parse(data.decode())
            layout.validate(saved)
            require(layout.identify(saved)['name'] == 'opd2409' and saved.guid == record['disk_guid'],
                    '机型或磁盘记录不符')
    for name in TRIPLET:
        path = regular(folder / 'android' / (name + '.img'))
        size = path.stat().st_size
        entry = record['android'][name]
        current = record['current'][name]
        require(type(entry['bytes']) is int and type(current['bytes']) is int and
                0 < size == entry['bytes'] == current['bytes'], name + ' 长度不符')
        require(record['android_source'] != 'current-stock-layout' or current == entry, name + ' 原厂记录不一致')
        with path.open('rb') as stream:
            require(hashlib.file_digest(stream, 'sha256').hexdigest() == entry['sha256'], name + ' 摘要不符')
    try:
        Installer.check_original_boot((folder / 'android/boot_a.img').read_bytes())
    except ValueError:
        raise BackupError('boot_a 含安装器、Linux 或 Stage 0 标记，请核对原厂备份') from None
    entries = record.get('bootloader', {})
    images = bootloader_files(folder, entries)
    return Verified(hashlib.sha256(raw).digest(), images, images.keys() - entries.keys())


def save(source, target):
    verified = check(source)
    require(not target.resolve().is_relative_to(source.resolve()), '目标须在备份源目录之外')
    target.mkdir(mode=0o700)
    try:
        (target / 'android').mkdir(mode=0o700)
        files = ['gpt.bin', 'table.txt'] + [f'android/{name}.img' for name in TRIPLET]
        if verified.images:
            (target / 'bootloader').mkdir(mode=0o700)
            files.extend(f'bootloader/{name}.img' for name in verified.images)
        # A partial copy must never look like a restore set, including after a process interruption.
        for name in [*files, 'backup.json']:
            dest = target / (name if name != 'backup.json' else '.record')
            with regular(source / name).open('rb') as src, dest.open('xb') as out:
                shutil.copyfileobj(src, out)
                out.flush()
                os.fsync(out.fileno())
        require(check(target, '.record') == verified, '副本与核验时的源记录或引导分区不同')
        (target / '.record').rename(target / 'backup.json')
    except BaseException:
        shutil.rmtree(target)
        raise
    return verified


def main():
    parser = argparse.ArgumentParser(description='离线核验 OPD2409 安装器备份，可另存为一份独立副本。不会连接设备。')
    parser.add_argument('source', type=Path, help='包含 backup.json 的本地目录')
    parser.add_argument('--save-to', type=Path, help='新目录，父目录必须存在')
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.save_to is None:
            verified = check(args.source)
        else:
            verified = save(args.source, args.save_to)
    except BackupError as error:
        parser.exit(1, f'核验失败。{error}\n')
    except FileExistsError:
        parser.exit(1, '目标已存在，未覆盖。\n')
    except (OSError, KeyError, TypeError, ValueError, AttributeError, IndexError):
        parser.exit(1, '核验或另存失败。检查备份文件、记录、目录权限和可用空间，目标目录不能已存在。\n')
    if verified.unlisted:
        print('注意，部分引导分区未列入原始记录，无法核对其原始内容。', file=sys.stderr)
    print('OPD2409 备份核验完成。仍须确认设备归属和实际恢复条件。')


if __name__ == '__main__':
    main()
