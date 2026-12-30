"""Private, fixed-layout runtime transfer. Never unpack a ZIP into the checkout directly."""

from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import zipfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/clash-replay'))
sys.path.insert(0, str(ROOT / 'tools/village-viewer'))
import intl_equipment
from portable_runtime import BINARIES, PORTABLE, digest, verify_portable

NAME = 'COCHelper-Runtime-19.32.21.zip'
DATA = Path('.tools/intl-inputs/190032022')
ART = Path('extracts/derived/village-viewer/apk-190032022')
IMAGE = Path('.tools/docker-probe/api34.tar')
BUILT = Path('macos/builds/nathannt/190032022')
PARTS = (DATA, ART, IMAGE, PORTABLE)
IMAGE_SHA = 'cb925941e6a6885923d6903c5b1c2eec575026f4c33f68371cb930bab6f30397'
INPUT_SHA = '47bbb6f9e800e512e5bd7f8e132399b2e845ab7db2af5b19006e66a2c25ac8d2'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def allowed(path):
    if path == IMAGE or path in (DATA / 'inputs.json', DATA / 'profile.json'):
        return True
    if path.parent == PORTABLE:
        return path.name in BINARIES
    if ART in path.parents:
        return path.suffix in ('.png', '.json', '.webp')
    return any(parent in path.parents and path.suffix in suffixes for parent, suffixes in (
        (DATA / 'lib/x86_64', ('.so',)), (DATA / 'assets', ('.csv',)),
        (DATA / 'game_database', ('.json', '.jsonl'))))


def regular(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size, f'Missing or invalid: {path}')
    return path


def validate(root, log):
    data, art = root / DATA, root / ART
    manifest = regular(data / 'inputs.json')
    require(digest(manifest) == INPUT_SHA, '19.32.21 inputs.json SHA-256 mismatch')
    info = json.loads(manifest.read_bytes())
    checks = {k: v for k, v in info['files'].items() if k.startswith(('assets/', 'lib/x86_64/'))}
    files = {p.relative_to(data).as_posix() for sub in ('assets', 'lib/x86_64')
             for p in (data / sub).rglob('*') if not p.is_dir()}
    require(files == set(checks), 'Unexpected runtime files: ' + str(sorted(files ^ checks.keys())[:5]))
    for name, expected in {**checks, 'profile.json': info['profile']}.items():
        require(digest(regular(data / name)) == expected, f'SHA-256 mismatch: {name}')
    db = data / 'game_database'
    meta = json.loads(regular(db / 'manifest.json').read_bytes())
    require(meta['provenance'] == info['source'] and len(list(db.glob('*/*.json'))) == info['counts']['entities'],
            'Incomplete or incompatible game_database')
    require(digest(regular(root / IMAGE)) == IMAGE_SHA, 'api34.tar SHA-256 mismatch')
    log(f"{len(checks)} inputs · {info['counts']['entities']} database records · API 34 ✓")
    report = json.loads(regular(art / 'report.json').read_bytes())
    require(str(report['build']) == '190032022' and report['static']
            and report.get('apk_sha256') == info['source']['apk_sha256'], 'Incompatible artwork report')
    _, gear = intl_equipment.verify_equipment(
        art, data / 'assets/logic/character_items.csv', info['source']['apk_sha256'], decode=False)
    log(f"{gear['active']} active equipment items · {gear['icons']} checked icons ✓")
    regular(art / 'shots.json')
    regular(art / 'reference-sprites/walls/manifest.json')
    sprites = art / 'rendered-sprites'
    for name in report['static']:
        require(not Path(name).is_absolute() and len(Path(name).parts) == 2 and '..' not in Path(name).parts and name.endswith('.png'), 'Invalid sprite')
        regular(sprites / name)
    for key in ('cake_thrower', 'inferno_candle_tower', 'headhunter_tower'):
        for level in range(1, 5):
            regular(sprites / f'buildings/{key}_lvl{level}.png')
    sheets = set()
    for index in ('index', 'scenery-extra'):
        clips = json.loads(regular(art / f'battle-clips/{index}.json').read_bytes())
        require(clips['sheets'], f'Empty index: {index}')
        sheets.update(clips['sheets'])
    for key in sheets:
        require(len(key) == 20 and all(c in '0123456789abcdef' for c in key), 'Invalid sheet key')
        regular(art / f'battle-clips/{key}.png')
    log(f"{len(report['static'])} sprites · {len(sheets)} sheets · 12/12 crafted stages ✓")


@contextmanager
def staging(root):
    # Finder can recreate .DS_Store while a temporary tree is being removed.
    folder = Path(tempfile.mkdtemp(prefix='.deploy-', dir=root / '.tools'))
    try:
        yield folder
    finally:
        for attempt in range(4):
            try:
                shutil.rmtree(folder)
                break
            except OSError as exc:
                if exc.errno != errno.ENOTEMPTY or attempt == 3:
                    raise
                time.sleep(.1)


def export_zip(root, log, progress):
    target = root / NAME
    require(not target.exists(), f'{NAME} already exists. Move it before exporting again.')
    binaries = root / PORTABLE if (root / PORTABLE).exists() else root / BUILT
    sources = {PORTABLE / name: regular(binaries / name) for name in BINARIES}
    sources[IMAGE] = regular(root / IMAGE)
    for part in (DATA, ART):
        for file in sorted((root / part).rglob('*')):
            relative = file.relative_to(root)
            if allowed(relative):
                require(file.resolve() == file, f'Unexpected symlink: {file}')
                sources[relative] = regular(file)
    size = sum(p.stat().st_size for p in sources.values())
    require(shutil.disk_usage(root).free > size + 100_000_000, 'Not enough free disk space')
    with staging(root) as folder:
        tmp = folder / NAME
        with zipfile.ZipFile(tmp, 'x', compresslevel=2) as archive:
            done = 0
            for name, file in sources.items():
                compression = zipfile.ZIP_STORED if name.suffix in ('.png', '.webp') else zipfile.ZIP_DEFLATED
                archive.write(file, str(name), compress_type=compression, compresslevel=2)
                done += file.stat().st_size
                progress(done / size)
        log(f'{len(sources)} files · {tmp.stat().st_size / 2**20:.1f} MiB')
        with zipfile.ZipFile(tmp) as archive:
            require(archive.testzip() is None, 'ZIP checksum failed')
        os.link(tmp, target)  # exclusive publication on the same volume
    log(str(target))


def unpack(archive, stage, progress):
    names = set()
    total = sum(i.file_size for i in archive.infolist())
    require(0 < total < 2 * 1024**3 and len(archive.infolist()) <= 30000, 'Invalid archive size')
    require(shutil.disk_usage(stage).free > total + 100_000_000, 'Not enough free disk space')
    done = 0
    for info in archive.infolist():
        name = info.filename
        path = Path(name)
        require(not path.is_absolute() and '..' not in path.parts and '\\' not in name and str(path) == name
                and name.casefold() not in names and allowed(path)
                and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG), f'Invalid entry: {name}')
        names.add(name.casefold())
        destination = stage / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info) as src, destination.open('xb') as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
        if path.parent == PORTABLE:
            destination.chmod(0o755)
        done += info.file_size
        progress(done / total)


def restore(root, log, progress):
    # Only missing top-level parts can be installed. Never merge into an existing tree.
    with staging(root) as stage:
        with zipfile.ZipFile(regular(root / NAME)) as archive:
            unpack(archive, stage, progress)
        validate(stage, log)
        verify_portable(stage / PORTABLE)
        for part in PARTS:
            dest = root / part
            require(dest.resolve() == dest, f'Unexpected symlink: {dest}')
            if dest.exists():
                log(f'Keep: {part}')
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            (stage / part).rename(dest)
            log(f'Installed: {part}')
