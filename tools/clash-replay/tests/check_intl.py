"""Check only the project API, optionally dlopen on the isolated ARM64 AVD."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from check_score_exports import check_file
from check_score_link import SOURCE, arm, build_art_probe, load
from prepare_cn_runtime import DEFAULT_NDK
from prepare_intl import ARM_HASH, OUTPUT, X86_HASH


def check(root, serial=None, d8=None):
    manifest = root / "inputs.json"
    arm.require(
        arm.sha(manifest)
        == "8b7245e18d807dc52be2a7c36a0c72a26a816c063988a89ae67b4c08ffc4a703",
        "Unexpected input set",
    )
    info = json.loads(manifest.read_bytes())
    for path, digest in info["files"].items():
        arm.require(arm.sha(root / path) == digest, "Input mismatch " + path)
    tools = DEFAULT_NDK / "toolchains/llvm/prebuilt/darwin-x86_64/bin"
    report = {k: v for k, v in info.items() if k != "files"}
    report["inputFilesChecked"] = len(info["files"])
    for abi, digest in [("arm64-v8a", ARM_HASH), ("x86_64", X86_HASH)]:
        lib = root / "lib" / abi / "libg.so"
        arm.require(arm.sha(lib) == digest, "Wrong ABI library")
        report[abi] = {"sha256": digest, **check_file(tools / "llvm-readelf", lib)}
    if serial:
        _, cmd = arm.offline_device(arm.DEFAULT_ADB, serial)
        expected = arm.ROOT / ".tools/native-arm-port/avd/WorkerOnly35.avd"
        arm.require(
            Path(cmd("emu", "avd", "path").splitlines()[0]).resolve()
            == expected.resolve(),
            "Wrong test AVD",
        )
        libs = root / "lib/arm64-v8a"
        files = {
            Path(k).name: v
            for k, v in info["files"].items()
            if k.startswith("lib/arm64-v8a/")
        }
        with TemporaryDirectory() as tmp:
            exe = Path(tmp) / "probe"
            subprocess.run(
                [
                    tools / "clang",
                    "--target=aarch64-linux-android29",
                    "-Wall",
                    "-Werror",
                    "-fPIE",
                    "-pie",
                    "-I",
                    SOURCE,
                    SOURCE / "tests/score_link.c",
                    "-ldl",
                    "-o",
                    exe,
                ],
                check=True,
                timeout=30,
            )
            report["arm64-v8a"]["probe"] = load(
                arm.DEFAULT_ADB, serial, exe, libs, files, "libg.so", seconds=15
            )
            if d8:
                temp = Path(tmp)
                dex = build_art_probe(temp, d8)
                control = arm.ROOT / "macos/builds/intl/model-190032019" / arm.PROVIDER
                (temp / control.name).write_bytes(control.read_bytes())
                positive = load(
                    arm.DEFAULT_ADB,
                    serial,
                    exe,
                    temp,
                    {**dex, control.name: arm.sha(control)},
                    control.name,
                    art=True,
                )
                arm.require(
                    positive["loaded"], "ART positive control failed: " + str(positive)
                )
                report["arm64-v8a"]["artControl"] = positive
                for name in files:
                    (temp / name).write_bytes((libs / name).read_bytes())
                report["arm64-v8a"]["artProbe"] = load(
                    arm.DEFAULT_ADB,
                    serial,
                    exe,
                    temp,
                    {**files, **dex},
                    "libg.so",
                    seconds=15,
                    art=True,
                )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial")
    p.add_argument("--d8", type=Path)
    args = p.parse_args()
    print(json.dumps(check(OUTPUT, args.serial, args.d8), indent=2))
