"""Opt-in Android protocol integration check on a clean, dedicated WorkerOnly35 AVD."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

SOURCE = Path(__file__).resolve().parents[1]


def expect(value, message):
    if not value:
        raise RuntimeError(message)


def check(adb, ndk, serial):
    def device(*args, stdin=None, rc=0):
        proc = subprocess.run(
            [adb, "-s", serial, *args],
            check=False,
            text=True,
            input=stdin,
            capture_output=True,
            timeout=30,
        )
        expect(
            proc.returncode == rc,
            f"{args}: {proc.returncode}: {proc.stdout} {proc.stderr}",
        )
        return proc.stdout.strip()

    expect(
        serial.startswith("emulator-") and serial[9:].isdecimal(),
        "Only an emulator is supported",
    )
    expect(device("emu", "avd", "name").splitlines()[0] == "WorkerOnly35", "Wrong AVD")
    expect(
        device("shell", "getprop", "ro.product.cpu.abi") == "arm64-v8a",
        "Wrong guest ABI",
    )
    expect(
        not device("shell", "pm", "list", "packages", "clashofclans"),
        "Expected no game installed",
    )
    expect(
        "Active default network: none"
        in device("shell", "dumpsys", "connectivity").splitlines(),
        "Expected offline AVD",
    )
    host = {"darwin": "darwin-x86_64", "linux": "linux-x86_64"}[sys.platform]
    clang = ndk / "toolchains/llvm/prebuilt" / host / "bin/clang"

    def build(*args):
        subprocess.run(args, check=True, stdout=subprocess.DEVNULL, timeout=45)

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for abi in ("arm64-v8a", "x86_64"):
            build(
                sys.executable,
                "-B",
                SOURCE / "clash_sim.py",
                "--abi",
                abi,
                "--ndk",
                ndk,
                "--worker-dir",
                root / abi,
            )
            target = "aarch64" if abi == "arm64-v8a" else "x86_64"
            # Upstream's existing *international* document profile, compile-only.
            build(
                clang,
                f"--target={target}-linux-android29",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-fPIC",
                "-DCOC_CLIENT_BUILD=190032005",
                "-c",
                SOURCE / "replay_document.c",
                "-o",
                root / abi / "document.o",
            )
        worker = root / "arm64-v8a/replay-worker"
        expect(
            not (worker.parent / "libclash_sim.so").exists(),
            "ARM build must not create a fake provider",
        )
        remote = "/data/local/tmp/worker-test-" + uuid4().hex
        device("shell", "mkdir", remote)
        try:
            exe = remote + "/replay-worker"
            so = remote + "/libclash_sim.so"
            device("push", worker, exe)
            device("shell", "chmod", "700", exe)

            def probe(expected, *mode):
                result = json.loads(
                    device("shell", exe, *mode, "--probe", rc=2 if expected else 0)
                )
                expect(
                    result["error"] == expected
                    and result["bridgeLoaded"] == (not expected)
                    and result["battleVerified"] is False
                    and result["workerAbi"] == "arm64-v8a",
                    result,
                )
                return result

            missing = probe("bridge_unavailable")

            def fixture(*flags):
                build(
                    clang,
                    "--target=aarch64-linux-android29",
                    "-Wall",
                    "-Werror",
                    "-fPIC",
                    "-shared",
                    "-I",
                    SOURCE,
                    *flags,
                    SOURCE / "tests/contract_only.c",
                    "-o",
                    root / "test.so",
                )
                device("push", root / "test.so", so)

            fixture("-DPARTIAL_PROVIDER")
            partial = probe("missing_clash_run_visual")
            score_partial = probe("missing_clash_run", "--score-only")
            fixture()
            complete = probe("")
            refused = json.loads(device("shell", exe, "not-a-game", "no-assets", rc=1))
            expect(refused == {"status": 501}, refused)
            raw = device(
                "shell",
                exe,
                "test-only",
                "no-assets",
                stdin="INFO\nRUN 2 0\n{}INFO\nQUIT\n",
            )
            hello, before, run, after = map(json.loads, raw.splitlines())
            expect(
                hello["version"] == 1 and before["pid"] == hello["pid"] == after["pid"],
                raw,
            )
            expect(run == {"status": 501} and "districtReplayVersion" not in hello, raw)
            return {
                "guest": "WorkerOnly35",
                "gameInstalled": False,
                "gameStarted": False,
                "missing": missing,
                "partial": partial,
                "scorePartial": score_partial,
                "contractOnly": complete,
                "protocol": "INFO -> RUN (501, no simulation) -> INFO -> QUIT",
                "battleVerified": False,
            }
        finally:
            device(
                "shell",
                "rm",
                "-f",
                remote + "/replay-worker",
                remote + "/libclash_sim.so",
            )
            device("shell", "rmdir", remote)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--adb", type=Path, required=True)
    p.add_argument("--ndk", type=Path, required=True)
    p.add_argument("--serial", required=True)
    args = p.parse_args()
    print(json.dumps(check(args.adb, args.ndk, args.serial), indent=2))
