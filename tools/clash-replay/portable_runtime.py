"""Pinned private Mac migration files. Standard library only (bootstrap Python 3.9+)."""

import hashlib
from pathlib import Path


PORTABLE = Path('macos/builds/nathannt/portable-190032019')
# Known 190032019 build from NDK 28.2.13676358, not values supplied by the ZIP.
BINARIES = {
    'bridge-build': 'e59793d1d2505e3a2c650c5774a4810120b1b9108eb08e17a359b9a201b4da39',
    'libclash_sim.so': 'e3c3b45077069b2607d41caa8877762900ab7c7dc34d6d34507efbef1b880035',
    'replay-worker': '8b637b2fc8c38a167830ad6c34285af86e0330bb0494b469c178fde91b341172',
}

# Existing offline packages report exits without fallen hero coordinates.
# Accept the matching pair only. The new worker needs the new library.
LEGACY_BINARIES = {
    'bridge-build': BINARIES['bridge-build'],
    'libclash_sim.so': '9de19b358d5a0899aa7e3e097b527102a28a43970d182c2781a007a40ae4a7d5',
    'replay-worker': 'a14ce5720edd9849c68093e12f7a93a93a13f089c7ccae66bb42c944bc53aa3c',
}


# Earlier private 19.32.18 bundles predate the TH19 building-variant fix.
LEGACY_BRIDGE = '4021a1de92016a6ebb28c58212cc95b1c3f268dd28f1e41d7eb397f4478c6560'


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def verify_build(directory):
    candidates = (BINARIES, LEGACY_BINARIES, {**LEGACY_BINARIES, 'libclash_sim.so': LEGACY_BRIDGE})
    for name in BINARIES:
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Unexpected portable binary: {name}')
        checksum = digest(path)
        candidates = tuple(build for build in candidates if build[name] == checksum)
        if not candidates:
            raise ValueError(f'Unexpected portable binary: {name}')


def verify_portable(directory):
    if directory.is_symlink() or {p.name for p in directory.iterdir() if p.name != '.DS_Store'} != set(BINARIES):
        raise ValueError(f'Unexpected portable runtime contents: {directory}')
    verify_build(directory)
