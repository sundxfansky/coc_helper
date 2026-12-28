"""Pinned private Mac migration files. Standard library only (bootstrap Python 3.9+)."""

import hashlib
from pathlib import Path


PORTABLE = Path('macos/builds/nathannt/portable-190032019')
# Known 190032019 build from NDK 28.2.13676358, not values supplied by the ZIP.
BINARIES = {
    'bridge-build': 'e59793d1d2505e3a2c650c5774a4810120b1b9108eb08e17a359b9a201b4da39',
    'libclash_sim.so': '4021a1de92016a6ebb28c58212cc95b1c3f268dd28f1e41d7eb397f4478c6560',
    'replay-worker': 'a14ce5720edd9849c68093e12f7a93a93a13f089c7ccae66bb42c944bc53aa3c',
}


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def verify_portable(directory):
    if directory.is_symlink() or {p.name for p in directory.iterdir() if p.name != '.DS_Store'} != set(BINARIES):
        raise ValueError(f'Unexpected portable runtime contents: {directory}')
    for name, expected in BINARIES.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or digest(path) != expected:
            raise ValueError(f'Unexpected portable binary: {name}')
