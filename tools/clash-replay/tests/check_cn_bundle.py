"""Test the original worker's directory and linkage pattern without installing an app."""

import argparse
import json
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from check_score_link import SOURCE, arm
from prepare_cn_runtime import DEFAULT_NDK, prepare


def build(root, clang):
    worker = root / "bundle-probe"
    library = root / "lib/libbundlecheck.so"
    common = [
        clang,
        "--target=aarch64-linux-android29",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-O2",
        "-I",
        SOURCE,
        SOURCE / "tests/bundle_probe.c",
    ]
    subprocess.run(
        [*common, "-fPIC", "-shared", "-DLOADER_DSO", "-ldl", "-o", library],
        check=True,
        timeout=45,
    )
    subprocess.run(
        [*common, "-fPIE", "-pie", "-L", root / "lib", "-lbundlecheck", "-o", worker],
        check=True,
        timeout=45,
    )
    return worker, library


def check(prefix, base, exe, library, seconds):
    is_control = library == "libcontrol.so"
    args = [
        *prefix,
        "shell",
        "-T",
        "timeout",
        "-s",
        "KILL",
        str(seconds),
        "env",
        "LD_LIBRARY_PATH=" + base + "/lib",
        exe,
        base + "/lib/" + library,
        base + "/assets",
        "control" if is_control else "stock",
    ]
    start = time.monotonic()
    res = subprocess.run(args, capture_output=True, timeout=seconds + 10, check=False)
    elapsed = round((time.monotonic() - start) * 1000)
    stages = res.stdout.decode(errors="replace").splitlines()
    result = {
        "library": library,
        "exit": res.returncode,
        "durationMs": elapsed,
        "stages": stages,
        "loaded": "loaderReturned" in stages,
        "timeoutSeconds": seconds,
        "reachedDeadline": res.returncode == 137 and elapsed >= seconds * 1000 - 100,
    }
    if res.stderr:
        result["diagnostic"] = res.stderr.decode(errors="replace").replace(
            base, "<job>"
        )[:350]
    if is_control:
        arm.require(
            res.returncode == 0 and "controlInitialized" in stages,
            "Control failed: " + str(result),
        )
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--adb", type=Path, default=arm.DEFAULT_ADB)
    p.add_argument("--serial", required=True)
    p.add_argument("--ndk", type=Path, default=DEFAULT_NDK)
    p.add_argument("--seconds", type=int, default=20)
    args = p.parse_args()
    arm.require(2 <= args.seconds <= 120, "Invalid timeout")
    _, cmd = arm.offline_device(args.adb, args.serial)
    expected = arm.ROOT / ".tools/native-arm-port/avd/WorkerOnly35.avd"
    arm.require(
        Path(cmd("emu", "avd", "path").splitlines()[0]).resolve() == expected.resolve(),
        "Wrong AVD",
    )
    tools = args.ndk / "toolchains/llvm/prebuilt/darwin-x86_64/bin"
    with TemporaryDirectory() as tmp:
        bundle = Path(tmp) / "bundle"
        info = prepare(args.apk, bundle, tools / "llvm-readelf", include_all=True)
        worker, library = build(bundle, tools / "clang")
        control = arm.OUT / "control" / arm.PROVIDER
        (bundle / "lib/libcontrol.so").write_bytes(control.read_bytes())
        report = {
            "identity": info["identity"],
            "sourceSha256": info["sourceSha256"],
            "battleVerified": False,
            "gameInstalled": False,
            "assetCount": sum(k.startswith("assets/") for k in info["files"]),
            "effects": info["effectIds"],
            "cases": [],
        }
        for all_libs in (False, True):
            files = {
                k: v
                for k, v in info["files"].items()
                if all_libs
                or k.startswith("assets/")
                or Path(k).name in info["requiredByGame"]
            }
            case = {"stockLibraries": sum(k.startswith("lib/") for k in files)}
            files.update(
                {
                    "lib/libbundlecheck.so": arm.sha(library),
                    "lib/libcontrol.so": arm.sha(control),
                }
            )
            with arm.staged_android(args.adb, args.serial, worker, bundle, files) as (
                prefix,
                base,
                exe,
            ):
                case["control"] = check(prefix, base, exe, "libcontrol.so", 5)
                if not all_libs:
                    case["individualDependencies"] = [
                        check(prefix, base, exe, name, 5)
                        for name in info["requiredByGame"]
                        if name != "libg.so"
                    ]
                case["stock"] = check(prefix, base, exe, "libg.so", args.seconds)
            report["cases"].append(case)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
