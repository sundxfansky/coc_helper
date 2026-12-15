"""Run a disposable app-context load check on the dedicated offline Android AVD."""

import argparse
import json
import os
import re
import secrets
import subprocess
import time
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from check_score_link import APK_SHA256, SOURCE, arm, dependencies

HOST = Path(__file__).resolve().parent / "android_host"
PACKAGE = "local.worker.loadcheck"


def build(root, sdk, apk):
    tools = sdk / "build-tools/36.0.0"
    ndk = sdk / "ndk/28.2.13676358/toolchains/llvm/prebuilt/darwin-x86_64/bin"
    jar = sdk / "platforms/android-36/android.jar"
    libs = root / "libs"
    files = dependencies(apk, libs, ndk / "llvm-readelf")
    control = arm.OUT / "control" / arm.PROVIDER
    password = secrets.token_hex(16)
    key = root / "key.jks"

    def run(*args):
        subprocess.run(
            args,
            cwd=root,
            check=True,
            stdout=subprocess.DEVNULL,
            timeout=60,
            env={**os.environ, "HOST_CHECK_KEY": password},
        )

    run(
        ndk / "clang",
        "--target=aarch64-linux-android29",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-O2",
        "-shared",
        "-fPIC",
        "-I",
        SOURCE,
        HOST / "hostcheck.c",
        "-ldl",
        "-o",
        libs / "libhostcheck.so",
    )
    run(
        "javac",
        "--release",
        "8",
        "-Xlint:-options",
        "-classpath",
        jar,
        "-d",
        root,
        HOST / "Check.java",
    )
    run(
        tools / "d8",
        "--lib",
        jar,
        "--min-api",
        "29",
        "--output",
        root,
        root / "local/worker/loadcheck/Check.class",
    )
    run(
        tools / "aapt2",
        "link",
        "-I",
        jar,
        "--manifest",
        HOST / "AndroidManifest.xml",
        "-o",
        "base.apk",
    )
    with zipfile.ZipFile(
        root / "base.apk", "a", compression=zipfile.ZIP_DEFLATED
    ) as bundle:
        bundle.write(root / "classes.dex", "classes.dex")
        for lib in [
            control,
            libs / "libhostcheck.so",
            *[libs / name for name in files],
        ]:
            bundle.write(lib, "lib/arm64-v8a/" + lib.name)
    run(tools / "zipalign", "4", "base.apk", "aligned.apk")
    run(
        "keytool",
        "-genkeypair",
        "-alias",
        "loadtest",
        "-keystore",
        key,
        "-storepass:env",
        "HOST_CHECK_KEY",
        "-keypass:env",
        "HOST_CHECK_KEY",
        "-dname",
        "CN=Local Test",
        "-keyalg",
        "RSA",
        "-validity",
        "1",
        "-noprompt",
    )
    run(
        tools / "apksigner",
        "sign",
        "--ks",
        key,
        "--ks-pass",
        "env:HOST_CHECK_KEY",
        "--out",
        "host.apk",
        "aligned.apk",
    )
    return {
        "apkSource": APK_SHA256,
        "control": arm.sha(control),
        "stockLibraries": files,
    }


def run_check(prefix, cmd, name, mode, seconds):
    start = time.monotonic()
    try:
        result = subprocess.run(
            [
                *prefix,
                "shell",
                "-T",
                "am",
                "instrument",
                "-w",
                "-r",
                "-e",
                "library",
                name,
                "-e",
                "mode",
                mode,
                PACKAGE + "/.Check",
            ],
            capture_output=True,
            timeout=seconds,
            check=False,
        )
        stdout = result.stdout
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or b""
        timed_out = True
    elapsed = round((time.monotonic() - start) * 1000)
    alive = (
        PACKAGE in cmd("shell", "ps", "-A", "-o", "NAME").splitlines()
        if timed_out
        else None
    )
    cmd("shell", "am", "force-stop", PACKAGE)
    lines = stdout.decode(errors="replace").splitlines()
    stages = [
        s.split("=", 1)[1]
        for s in lines
        if s.startswith("INSTRUMENTATION_STATUS: step=")
    ]
    check = {
        "library": name,
        "mode": mode,
        "durationMs": elapsed,
        "timeout": timed_out,
        "stages": stages,
    }
    if timed_out:
        check["aliveAtTimeout"] = alive
    for line in lines:
        match = re.fullmatch(
            r"INSTRUMENTATION_RESULT: (api|failure|shortMsg|longMsg)=(.*)", line
        )
        if match:
            check[match[1]] = match[2][:500]
    if not stages and not timed_out:
        raise RuntimeError("Host did not start: " + str(lines[:5]))
    return check


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--sdk", type=Path, default=Path.home() / "Library/Android/sdk")
    p.add_argument("--serial", required=True)
    p.add_argument("--seconds", type=int, default=20)
    p.add_argument(
        "--preload",
        action="store_true",
        help="Load all packaged dependencies in the same process before the candidate",
    )
    args = p.parse_args()
    args.sdk = args.sdk.resolve()
    arm.require(2 <= args.seconds <= 120, "Use 2 to 120 seconds")
    prefix, cmd = arm.offline_device(args.sdk / "platform-tools/adb", args.serial)
    arm.require(
        not cmd("shell", "pm", "list", "packages", PACKAGE),
        "Test package already installed",
    )
    expected = arm.ROOT / ".tools/native-arm-port/avd/WorkerOnly35.avd"
    arm.require(
        Path(cmd("emu", "avd", "path").splitlines()[0]).resolve() == expected.resolve(),
        "Unexpected AVD directory",
    )
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        report = build(root, args.sdk, args.apk)
        report.update(
            preloaded=args.preload,
            apiLevel=int(cmd("shell", "getprop", "ro.build.version.sdk")),
            gameInstalled=False,
            battleVerified=False,
            timeoutSeconds=args.seconds,
            checks=[],
        )
        arm.require(
            "Success" in cmd("install", "-t", str(root / "host.apk")),
            "Test install failed",
        )
        try:
            for name in ("clash_sim", "dependencies", "g"):
                if name == "dependencies":
                    modes = ("ndk",)
                elif args.preload:
                    modes = ("java-preload", "ndk-preload")
                else:
                    modes = ("java", "ndk", "java-main", "ndk-main")
                for mode in modes:
                    result = run_check(prefix, cmd, name, mode, args.seconds)
                    if name == "clash_sim":
                        arm.require(
                            result.get("api") == "initialize=1,run=1,controlStatus=0"
                            and not result["timeout"]
                            and "finished" in result["stages"],
                            str(result),
                        )
                    report["checks"].append(result)
        finally:
            arm.require(
                "Success" in cmd("uninstall", PACKAGE), "Temporary host cleanup failed"
            )
    report["hostRemoved"] = not cmd("shell", "pm", "list", "packages", PACKAGE)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
