"""Pinned private Mac migration files. Standard library only (bootstrap Python 3.9+)."""

import hashlib
from pathlib import Path


PORTABLE = Path('macos/builds/nathannt/portable-190032022')
# Known 190032022 build from NDK 28.2.13676358, not values supplied by the ZIP.
BINARIES = {
    'bridge-build': 'e59793d1d2505e3a2c650c5774a4810120b1b9108eb08e17a359b9a201b4da39',
    'libclash_sim.so': '630fd36535c92fee13c0b62405f0e2bd38574ea52bc3cdf05a2795e0ae5d27d4',
    'replay-worker': '8b637b2fc8c38a167830ad6c34285af86e0330bb0494b469c178fde91b341172',
}


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def verify_build(directory):
    for name, expected in BINARIES.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or digest(path) != expected:
            raise ValueError(f'Unexpected portable binary: {name}')


def verify_portable(directory):
    if directory.is_symlink() or {p.name for p in directory.iterdir() if p.name != '.DS_Store'} != set(BINARIES):
        raise ValueError(f'Unexpected portable runtime contents: {directory}')
    verify_build(directory)
