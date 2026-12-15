"""Check prerequisites locally; only an explicit --serial starts the original host."""

import argparse
import os
from pathlib import Path
import platform
import sys

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "tools/village-viewer"
sys.path.insert(0, str(VIEWER))
import serve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--serial", help="Dedicated offline Android x86_64 VM (not a regular device)"
    )
    parser.add_argument("--bundle", type=Path, default=serve.PREPARED_BUNDLE)
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args()
    adb = serve.DEFAULT_ADB
    sdk = adb.parent.parent
    print("Mac host:", platform.machine(), "Python", platform.python_version())
    print(
        "Android SDK system images:",
        sorted(set(p.name for p in sdk.glob("system-images/*/*/*") if p.is_dir())),
    )
    print(
        "Required guest: offline Android x86_64 · version:",
        serve.GAME_PROVENANCE["apk_version"],
    )
    checks = {
        f"ADB · {adb}": adb.is_file() and os.access(adb, os.X_OK),
        f"Database · {serve.DATABASE}": serve.matching_database(serve.DATABASE.parent),
        f"Runtime · {args.bundle}": serve.ready_bundle(args.bundle),
    }
    for message, ok in checks.items():
        print("OK" if ok else "MISSING", message)
    if not args.serial:
        print("Local checks only. No device contacted.")
        return
    if not all(checks.values()):
        parser.error("Missing upstream runtime or database; no device contacted.")
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-B",
            str(VIEWER / "serve.py"),
            "--public-layouts",
            "--resident-backend",
            "adb",
            "--resident-workers",
            "1",
            "--resident-bundle",
            str(args.bundle),
            "--replay-adb",
            str(adb),
            "--android-serial",
            args.serial,
            "--port",
            str(args.port),
        ],
    )


if __name__ == "__main__":
    main()
