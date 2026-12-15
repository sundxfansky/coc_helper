"""Compare NDK link and Android load of the two public score API names only.

An explicit --serial invokes the system loader (including ELF constructors)
on a disposable, offline test AVD. No game application or replay is started.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
import arm_score as arm

APK_SHA256 = "446bdd8f30afa1b6c7100cda81ad9d2d572c3577c199928a99c3adc519a40920"


def dependencies(apk, root, readelf):
    # Only unmodified, declared ARM64 dependencies from the exact local archive.
    # No APK installation, other ABIs, application resources or replacement libs.
    root.mkdir()
    with apk.open("rb") as stream:
        arm.require(
            hashlib.file_digest(stream, "sha256").hexdigest() == APK_SHA256,
            "Unexpected archive",
        )
        with zipfile.ZipFile(stream) as package:
            pending = ["libg.so"]
            files = {}
            while pending:
                name = pending.pop()
                entry = "lib/arm64-v8a/" + name
                if name in files or entry not in package.namelist():
                    continue
                path = root / name
                path.write_bytes(package.read(entry))
                arm.arm_elf(path)
                files[name] = arm.sha(path)
                table = subprocess.check_output(
                    [readelf, "-d", path], text=True, timeout=10
                )
                pending.extend(
                    re.findall(r"\(NEEDED\).*?\[(lib[A-Za-z0-9_+.-]+\.so)\]", table)
                )
    arm.require(files.get("libg.so") == arm.GAME_HASH, "Unexpected game library")
    return files


def load(adb, serial, exe, root, files, name, *, art=False, seconds=20):
    with arm.staged_android(adb, serial, exe, root, files) as (prefix, base, probe_exe):
        run = [
            *prefix,
            "shell",
            "-T",
            "timeout",
            "-s",
            "KILL",
            str(seconds),
            "env",
            "LD_LIBRARY_PATH=" + base,
        ]
        if art:
            dex = base + "/classes.dex"
            subprocess.run(
                [*prefix, "shell", "chmod", "444", dex], check=True, timeout=10
            )
            run.extend(
                ["CLASSPATH=" + dex, "app_process", "/system/bin", "LoadLibrary"]
            )
        else:
            run.append(probe_exe)
        run.append(base + "/" + name)
        start = time.monotonic()
        try:
            result = subprocess.run(
                run, capture_output=True, timeout=seconds + 8, check=False
            )
            code, out, err = result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired as e:
            code, out, err = None, e.stdout or b"", e.stderr or b""
        lines = out.decode(errors="replace").splitlines()
        check = {
            "probeExit": code,
            "timeoutSeconds": seconds,
            "durationMs": round((time.monotonic() - start) * 1000),
            "enteredLoader": ("probe:load" if art else "probe:dlopen") in lines,
            "loaded": "probe:loaded" in lines,
        }
        for line in lines:
            if line.startswith("probe:api:"):
                check["publicAPI"] = json.loads(line.removeprefix("probe:api:"))
        if code != 0:
            check["loaderDiagnostic"] = (
                err.decode(errors="replace").replace(base, "<job>").strip()[:500]
            )
        return check


def build_art_probe(directory, d8):
    subprocess.run(
        [
            "javac",
            "--release",
            "8",
            "-Xlint:-options",
            "-d",
            directory,
            SOURCE / "tests/LoadLibrary.java",
        ],
        check=True,
        timeout=30,
    )
    subprocess.run(
        [
            d8,
            "--min-api",
            "29",
            "--output",
            directory,
            directory / "LoadLibrary.class",
        ],
        check=True,
        timeout=30,
    )
    dex = {"classes.dex": arm.sha(directory / "classes.dex")}
    return dex


def probe(ndk, adb, serial, apk, d8, seconds):
    host = {"darwin": "darwin-x86_64", "linux": "linux-x86_64"}[sys.platform]
    clang = ndk / "toolchains/llvm/prebuilt" / host / "bin/clang"
    cc = [
        clang,
        "--target=aarch64-linux-android29",
        "-Wall",
        "-Werror",
        "-I",
        SOURCE,
        SOURCE / "tests/score_link.c",
    ]
    report = {
        "ndk": ndk.name,
        "abi": "arm64-v8a",
        "battleVerified": False,
        "checks": {},
    }
    control = arm.OUT / "control" / arm.PROVIDER
    with TemporaryDirectory() as tmp:
        exe = Path(tmp) / "probe"
        if serial:
            subprocess.run(
                [*cc, "-fPIE", "-pie", "-ldl", "-o", exe], check=True, timeout=45
            )
        for name, path in [("control", control), ("cnGameLibrary", arm.CN_LIBRARY)]:
            arm.arm_elf(path)
            digest = arm.sha(path)
            if name == "cnGameLibrary":
                arm.require(digest == arm.GAME_HASH, "Wrong CN library")
            check = {"sha256": digest}
            report["checks"][name] = check
            link = subprocess.run(
                [
                    *cc,
                    "-DTEST_LINK",
                    "-fPIC",
                    "-shared",
                    "-Wl,--no-undefined",
                    path,
                    "-o",
                    Path(tmp) / "link.so",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=45,
            )
            check["ndkLinked"] = link.returncode == 0
            if link.returncode:
                check["linkDiagnostic"] = link.stderr.replace(
                    str(path), path.name
                ).splitlines()[0]
            if not serial:
                continue
            check.update(
                load(adb, serial, exe, path.parent, {path.name: digest}, path.name)
            )
        if apk:
            directory = Path(tmp) / "libs"
            files = dependencies(apk, directory, clang.with_name("llvm-readelf"))
            check = {"apkSha256": APK_SHA256, "files": files}
            if serial:
                check.update(
                    load(adb, serial, exe, directory, files, "libg.so", seconds=seconds)
                )
            report["checks"]["cnWithPackagedDependencies"] = check
            if d8 and serial:
                dex = build_art_probe(directory, d8)
                (directory / control.name).write_bytes(control.read_bytes())
                art_control = load(
                    adb,
                    serial,
                    exe,
                    directory,
                    {**dex, control.name: arm.sha(control)},
                    control.name,
                    art=True,
                )
                report["checks"]["artControl"] = art_control
                if art_control["loaded"]:
                    report["checks"]["artCnWithPackagedDependencies"] = load(
                        adb,
                        serial,
                        exe,
                        directory,
                        {**dex, **files},
                        "libg.so",
                        art=True,
                        seconds=seconds,
                    )
        positive = report["checks"]["control"]
        arm.require(
            positive["ndkLinked"]
            and (
                not serial
                or positive.get("publicAPI")
                == {"clash_initialize": True, "clash_run": True}
            ),
            "Positive control failed: " + str(positive),
        )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ndk", type=Path, required=True)
    p.add_argument("--adb", type=Path, default=arm.DEFAULT_ADB)
    p.add_argument("--serial")
    p.add_argument(
        "--apk",
        type=Path,
        help="Read only the stock ARM64 dependencies from this exact archive",
    )
    p.add_argument(
        "--d8", type=Path, help="Also test System.load on ART; needs --serial and --apk"
    )
    p.add_argument(
        "--seconds",
        type=int,
        default=20,
        help="Timeout for testing the complete library set (1-120s)",
    )
    args = p.parse_args()
    if not 1 <= args.seconds <= 120:
        p.error("--seconds must be 1 to 120")
    if args.d8 and not (args.serial and args.apk):
        p.error("--d8 requires --serial and --apk")
    print(
        json.dumps(
            probe(args.ndk, args.adb, args.serial, args.apk, args.d8, args.seconds),
            indent=2,
        )
    )
