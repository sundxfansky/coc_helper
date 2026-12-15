"""Offline check of the two public score API names. Does not load native code."""

import argparse
import hashlib
import json
import re
import subprocess
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from check_score_link import APK_SHA256, arm

API = ("clash_initialize", "clash_run")


def score_exports(table):
    names = set()
    for line in table.splitlines():
        fields = line.split()
        if (
            len(fields) < 8
            or fields[3] not in ("FUNC", "IFUNC")
            or fields[4] not in ("GLOBAL", "WEAK")
        ):
            continue
        if fields[5] not in ("DEFAULT", "PROTECTED") or fields[6] == "UND":
            continue
        name = fields[7].split("@", 1)[0]
        if name in API:
            names.add(name)
    return sorted(names)


def check_file(tool, path):
    res = subprocess.run(
        [tool, "--dyn-syms", "--wide", path],
        capture_output=True,
        check=False,
        timeout=15,
    )
    image = path.read_bytes()
    return {
        "matchingExports": score_exports(res.stdout.decode(errors="replace")),
        "literalNames": [name for name in API if name.encode() + b"\0" in image],
        "readelfWarning": bool(res.stderr or res.returncode),
    }


def inspect(apk, tool):
    report = {
        "sha256": APK_SHA256,
        "abi": "arm64-v8a",
        "requested": list(API),
        "scanned": 0,
        "matches": {},
        "warnings": [],
        "battleVerified": False,
    }
    control = arm.OUT / "control" / arm.PROVIDER
    report["control"] = check_file(tool, control)
    arm.require(
        report["control"]["matchingExports"] == list(API), "Unexpected control API"
    )
    with apk.open("rb") as stream, TemporaryDirectory() as tmp:
        arm.require(
            hashlib.file_digest(stream, "sha256").hexdigest() == APK_SHA256,
            "Unexpected archive",
        )
        with zipfile.ZipFile(stream) as package:
            for entry in package.namelist():
                if not re.fullmatch(r"lib/arm64-v8a/[^/]+\.so", entry):
                    continue
                path = Path(tmp) / "candidate.so"
                path.write_bytes(package.read(entry))
                check = check_file(tool, path)
                report["scanned"] += 1
                if check["matchingExports"] or check["literalNames"]:
                    report["matches"][entry] = check
                if check["readelfWarning"]:
                    report["warnings"].append(entry)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument(
        "--readelf",
        type=Path,
        default=Path.home()
        / "Library/Android/sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin/llvm-readelf",
    )
    args = p.parse_args()
    print(json.dumps(inspect(args.apk, args.readelf), indent=2))
