"""Time the CN library's public dlopen boundary on a dedicated offline AVD.

No SDK methods are invoked. A sample is evidence of activity, not progress.
"""

import argparse
import json
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from check_score_link import SOURCE, arm
from prepare_cn_runtime import DEFAULT_NDK

INPUTS = arm.ROOT / ".tools/cn-inputs/191000001"
INPUTS_SHA256 = "a871e3e5c717d8bf49c94fd35c1de6cd23d80a7bb938f35a70b26e2a27cac424"
FIELDS = (
    "wallUs",
    "callerCpuUs",
    "processCpuUs",
    "peakRssKiB",
    "minorFaults",
    "majorFaults",
    "mainLoopPolls",
)


def parse(output, rc, elapsed_ms, seconds):
    rows = []
    for line in output.splitlines():
        if not line.startswith("budget:"):
            continue
        _, stage, *values = line.split(":")
        arm.require(
            stage in ("enter", "sample", "loaded", "error")
            and len(values) == len(FIELDS),
            "Malformed resource sample",
        )
        row = {"stage": stage, **dict(zip(FIELDS, map(int, values), strict=True))}
        arm.require(all(row[k] >= 0 for k in FIELDS), "Negative counters")
        if rows:
            arm.require(
                rows[-1]["stage"] in ("enter", "sample")
                and stage != "enter"
                and all(row[k] >= rows[-1][k] for k in FIELDS),
                "Nonmonotonic resource sample",
            )
        else:
            arm.require(stage == "enter", "No initial measurement")
        rows.append(row)
    arm.require(rows, "No measurements from probe")
    last = rows[-1]
    if last["stage"] == "loaded" and rc == 0:
        status = "returned"
    elif last["stage"] == "error" and rc == 1:
        status = "loaderError"
    elif (
        rc == 137
        and elapsed_ms >= seconds * 1000 - 100
        and last["stage"] in ("enter", "sample")
    ):
        status = "deadline"
    else:
        status = "unexpectedExit"
    report = {
        "status": status,
        "exit": rc,
        "elapsedMs": elapsed_ms,
        "deadlineSeconds": seconds,
        "measurements": rows,
    }
    tail = [r for r in rows if r["wallUs"] >= 1_000_000]
    if len(tail) >= 2 and last["wallUs"] - tail[0]["wallUs"] >= 1_000_000:
        start = tail[0]
        wall = last["wallUs"] - start["wallUs"]
        report["afterFirstSecond"] = {
            "fromUs": start["wallUs"],
            "toUs": last["wallUs"],
            "callerCpuCores": round(
                (last["callerCpuUs"] - start["callerCpuUs"]) / wall, 5
            ),
            "processCpuCores": round(
                (last["processCpuUs"] - start["processCpuUs"]) / wall, 5
            ),
            "peakRssGrowthKiB": last["peakRssKiB"] - start["peakRssKiB"],
            "additionalMajorFaults": last["majorFaults"] - start["majorFaults"],
        }
    return report


def measure(prefix, base, probe, name, seconds, mode):
    cmd = [
        *prefix,
        "shell",
        "-T",
        "timeout",
        "-s",
        "KILL",
        str(seconds),
        "env",
        "LD_LIBRARY_PATH=" + base + "/lib",
        probe,
        base + "/lib/" + name,
        mode,
    ]
    start = time.monotonic_ns()
    result = subprocess.run(cmd, capture_output=True, timeout=seconds + 10, check=False)
    elapsed = round((time.monotonic_ns() - start) / 1e6)
    return parse(
        result.stdout.decode(errors="replace"), result.returncode, elapsed, seconds
    )


def check(serial, seconds, ndk, adb):
    arm.require(5 <= seconds <= 60, "Use a 5 to 60 second deadline")
    manifest = INPUTS / "inputs.json"
    arm.require(arm.sha(manifest) == INPUTS_SHA256, "Unexpected runtime inputs")
    info = json.loads(manifest.read_bytes())
    arm.require(
        arm.same_build(info) and info["files"][arm.GAME] == arm.GAME_HASH, "Wrong build"
    )
    _, device = arm.offline_device(adb, serial)
    expected = arm.ROOT / ".tools/native-arm-port/avd/WorkerOnly35.avd"
    arm.require(
        Path(device("emu", "avd", "path").splitlines()[0]).resolve()
        == expected.resolve(),
        "Wrong AVD",
    )
    arm.require(
        device("shell", "getprop", "sys.boot_completed") == "1", "AVD boot incomplete"
    )
    report = {
        "identity": info["identity"],
        "inputManifestSha256": INPUTS_SHA256,
        "stockLibraries": len(info["requiredByGame"]),
        "gameInstalled": False,
        "battleVerified": False,
        "apiLevel": int(device("shell", "getprop", "ro.build.version.sdk")),
        "guestPageBytes": int(device("shell", "getconf", "PAGE_SIZE")),
        "checks": {},
    }
    src = SOURCE / "tests/loader_budget.c"
    with TemporaryDirectory() as temp:
        path = Path(temp) / "probe"
        clang = ndk / "toolchains/llvm/prebuilt/darwin-x86_64/bin/clang"
        subprocess.run(
            [
                clang,
                "--target=aarch64-linux-android29",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-fPIE",
                "-pie",
                src,
                "-ldl",
                "-landroid",
                "-o",
                path,
            ],
            check=True,
            timeout=30,
        )
        report.update(probeSha256=arm.sha(path), sourceSha256=arm.sha(src))
        with arm.staged_android(adb, serial, path, INPUTS, info["files"]) as (
            prefix,
            base,
            exe,
        ):
            for mode in ("main", "looper"):
                tests = {}
                report["checks"][mode] = tests
                tests["negative"] = measure(
                    prefix, base, exe, "missing-test-only.so", 5, mode
                )
                arm.require(
                    tests["negative"]["status"] == "loaderError",
                    "Negative control failed",
                )
                tests["dependency"] = measure(
                    prefix, base, exe, "libscid_sdk.so", 5, mode
                )
                arm.require(
                    tests["dependency"]["status"] == "returned",
                    "Dependency control failed",
                )
                tests["stock"] = measure(prefix, base, exe, "libg.so", seconds, mode)
                for case in tests.values():
                    arm.require(
                        (case["measurements"][-1]["mainLoopPolls"] > 0)
                        == (mode == "looper"),
                        "Wrong host mode",
                    )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial", required=True)
    p.add_argument("--seconds", type=int, default=15)
    p.add_argument("--ndk", type=Path, default=DEFAULT_NDK)
    p.add_argument("--adb", type=Path, default=arm.DEFAULT_ADB)
    a = p.parse_args()
    print(json.dumps(check(a.serial, a.seconds, a.ndk, a.adb), indent=2))
