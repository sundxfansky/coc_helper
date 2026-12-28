"""COCHelper release numbers, independent of the installed game resources."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
BASE = "APP_VERSION_BASE"
VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")


def source_version(root=ROOT, *, release=False):
    """Count only mainline commits since the owner last set the base version."""
    def git(*args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", *args], cwd=root, text=True,
            stderr=subprocess.DEVNULL, timeout=10,
        ).strip()

    revision = "local"
    try:
        # A source archive may itself be inside another Git repository.
        if not (root / ".git").exists():
            raise ValueError("Missing COCHelper Git history")
        revision = git("rev-parse", "HEAD")
        if git("rev-parse", "--is-shallow-repository") != "false":
            raise ValueError("Fetch the full Git history to calculate the app version")
        base = (root / BASE).read_text(encoding="ascii").strip()
        if not VERSION.fullmatch(base):
            raise ValueError(f"Invalid {BASE}, expected major.minor.patch")
        start = git("log", "--first-parent", "-1", "--format=%H", revision, "--", BASE)
        dirty = git("status", "--porcelain", "--untracked-files=normal")
        if release and (dirty or not start):
            raise ValueError("Release builds require committed sources and version base")
        count = int(git("rev-list", "--first-parent", "--count", f"{start}..{revision}")) if start else 0
        series, patch = base.rsplit(".", 1)
        version = f"{series}.{int(patch) + count}"
        if dirty or not start:
            version += "-dev"
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if release:
            raise ValueError(f"Cannot determine release version: {exc}") from exc
        # An incomplete history must never look like a published release.
        version = "local"
    return {"appVersion": version, "revision": revision}


def viewer_versions(resource_version, *, container=False):
    if container:
        info = {"appVersion": os.environ.get("COCHELPER_APP_VERSION", "local"),
                "revision": os.environ.get("COCHELPER_REVISION", "local")}
    else:
        info = source_version()
    return {**info, "resourceVersion": resource_version}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--release", action="store_true", help="Require a clean checkout with full history")
    mode.add_argument("--check", action="store_true", help="Compare the running /health JSON on stdin")
    args = parser.parse_args()
    try:
        info = source_version(release=args.release)
        if args.check:
            health = json.load(sys.stdin)
            matches = isinstance(health, dict) and all(health.get(k) == v for k, v in info.items())
            sys.exit(0 if matches else 1)
        print(info["appVersion"])
    except ValueError as exc:
        sys.exit(str(exc))
