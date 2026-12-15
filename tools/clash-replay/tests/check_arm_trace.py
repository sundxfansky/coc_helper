"""Run a synthetic ABI vector on a clean offline worker, not a CN battle."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
import arm_score as arm
import arm_trace
from clash_sim import build_worker


def check(ndk, adb, serial):
    host = {"darwin": "darwin-x86_64", "linux": "linux-x86_64"}[sys.platform]
    clang = ndk / "toolchains/llvm/prebuilt" / host / "bin/clang"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        build_worker(root, ndk=ndk, abi="arm64-v8a")
        worker = root / "replay-worker"
        lib = root / arm.PROVIDER
        lib.parent.mkdir()
        subprocess.run(
            [
                clang,
                "--target=aarch64-linux-android29",
                "-Wall",
                "-Werror",
                "-O2",
                "-I",
                SOURCE,
                "-fPIC",
                "-shared",
                SOURCE / "tests/trace_contract.c",
                "-o",
                lib,
            ],
            check=True,
            timeout=30,
        )
        files = {arm.PROVIDER: arm.sha(lib)}
        with arm.staged_android(adb, serial, worker, root, files) as (
            prefix,
            base,
            exe,
        ):
            start = [
                *prefix,
                "shell",
                "-T",
                "env",
                "LD_LIBRARY_PATH=" + base + "/lib",
                exe,
            ]
            refuse = subprocess.run(
                [*start, base + "/lib/libg.so", base + "/assets"],
                capture_output=True,
                timeout=10,
                check=False,
            )
            arm.require(
                refuse.returncode != 0 and json.loads(refuse.stdout) == {"status": 409},
                "Test vector accepted game paths",
            )
            with arm.ReplayPool(
                1, worker_command=[*start, "trace-test-only", "no-assets"]
            ) as pool:
                doc = {
                    "level": {"buildings": [{"id": 41, "data": 42}]},
                    "end_tick": 16,
                    "cmd": [{"ct": 7, "c": {"base": {"t": 3}}}],
                }
                result = arm_trace.capture(
                    pool, doc, {"stars": 3, "destruction": 100, "finalTick": 16}
                )
                frames = result["frames"]
                arm.require(
                    [r["tick"] for r in frames] == [0, 3, 4, 8, 16]
                    and frames[0]["health"] == [[41, 123.45, 123.45]]
                    and frames[2]["actors"]
                    == [[43, 44, 4, -4, 100, 100, 0, 2, -1, -1, 41, 0]]
                    and not result["independentFramesMatched"],
                    "Protocol vector mismatch",
                )
                arm.require(
                    result["commands"] == [{"tick": 3, "applied": [True]}]
                    and result["resetMatched"],
                    "Live input mismatch",
                )
        control = arm.OUT / "model-191000001" / arm.PROVIDER
        with arm.staged_android(
            adb,
            serial,
            worker,
            arm.OUT / "model-191000001",
            {arm.PROVIDER: arm.sha(control)},
        ) as (prefix, base, exe):
            probe = subprocess.run(
                [
                    *prefix,
                    "shell",
                    "-T",
                    "env",
                    "LD_LIBRARY_PATH=" + base + "/lib",
                    exe,
                    "--probe",
                ],
                capture_output=True,
                timeout=10,
                check=False,
            )
            arm.require(
                probe.returncode == 2
                and json.loads(probe.stdout)["error"] == "control_not_full_runtime",
                "Model accepted for full mode",
            )
        return {
            "testOnly": True,
            "worker": arm.sha(worker),
            "providerFixture": files[arm.PROVIDER],
            "guest": "WorkerOnly35",
            "gameInstalled": False,
            "gameLibraryLoaded": False,
            "battleVerified": False,
            "samplesChecked": len(frames),
            "livePasses": result["liveRuns"],
            "resetMatched": result["resetMatched"],
            "fixtureRejectsGamePaths": True,
            "fullModeRejectsModel": True,
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ndk", type=Path, required=True)
    p.add_argument("--adb", type=Path, default=arm.DEFAULT_ADB)
    p.add_argument("--serial", required=True)
    a = p.parse_args()
    print(json.dumps(check(a.ndk, a.adb, a.serial), indent=2))
