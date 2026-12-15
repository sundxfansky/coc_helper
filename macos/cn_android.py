"""Local ARM64 Android client check. Does not provide a standalone battle worker."""

import argparse
import json
import os
import subprocess as sp
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SDK = Path(os.environ.get("ANDROID_HOME", Path.home() / "Library/Android/sdk"))
LAB = Path(os.environ.get("COCHELPER_CN_AVD_HOME", ROOT / ".tools/cn-avd-sandbox")).resolve()
NAME = "NativeCnLab35"
GUEST = LAB / f"{NAME}.avd"
PORT = "5576"
SERIAL = "emulator-" + PORT
ADB = SDK / "platform-tools/adb"
PKG = "com.tencent.tmgp.supercell.clashofclans"
MAIN = PKG + "/com.supercell.titan.tencent.GameAppTencent"


def output(*args, timeout=15):
    return sp.check_output(args, text=True, timeout=timeout, stderr=sp.PIPE).strip()


def adb(*args, timeout=15):
    return output(ADB, "-s", SERIAL, *args, timeout=timeout)


def verify_guest():
    # Never select the default USB phone, BlueStacks, or another VM using the same port.
    path = Path(adb("emu", "avd", "path").splitlines()[0])
    if (
        not GUEST.is_dir()
        or path.resolve() != GUEST.resolve()
        or adb("emu", "avd", "name").splitlines()[0] != NAME
    ):
        raise RuntimeError("端口不是本项目的独立模拟器，已停止。")


def offline():
    return (
        adb("shell", "cmd", "connectivity", "airplane-mode") == "enabled"
        and "Active default network: none"
        in adb("shell", "dumpsys", "connectivity").splitlines()
    )


def boot():
    if (
        not GUEST.is_dir()
        or f"path={GUEST}" not in (LAB / f"{NAME}.ini").read_text().splitlines()
    ):
        raise RuntimeError("未找到专用 AVD。不会改用其他设备。")
    if SERIAL in output(ADB, "devices").split():
        verify_guest()
        return None
    env = dict(
        os.environ,
        ANDROID_AVD_HOME=str(LAB),
        ANDROID_EMULATOR_HOME=str(LAB),
        ANDROID_HOME=str(SDK),
    )
    with (LAB / "launch.log").open("w") as log:
        child = sp.Popen(
            [
                SDK / "emulator/emulator",
                "-avd",
                NAME,
                "-port",
                PORT,
                "-no-boot-anim",
                "-no-snapshot",
                "-no-audio",
                "-no-metrics",
                "-gpu",
                "swiftshader",
                "-cores",
                "4",
                "-memory",
                "4096",
                "-camera-back",
                "none",
                "-camera-front",
                "none",
            ],
            env=env,
            stdout=log,
            stderr=sp.STDOUT,
        )
    try:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise RuntimeError(f"模拟器退出，请查看 {LAB}/launch.log")
            try:
                if adb("shell", "getprop", "sys.boot_completed", timeout=3) == "1":
                    verify_guest()
                    return child
            except (sp.CalledProcessError, sp.TimeoutExpired):
                pass
            time.sleep(1)
        raise RuntimeError("模拟器启动超时")
    except BaseException:
        if child.poll() is None:
            child.terminate()
        raise


def verify_package():
    verify_guest()
    if not offline():
        raise RuntimeError(
            "专用模拟器未处于离线状态，请先在模拟器中开启飞行模式并关闭 Wi-Fi。"
        )
    info = adb("shell", "dumpsys", "package", PKG)
    for expected in (
        "versionCode=191000001 ",
        "versionName=19.100.1\n",
        "primaryCpuAbi=arm64-v8a\n",
    ):
        if expected not in info:
            raise RuntimeError("专用模拟器未安装对应国服版本或 ABI 不符。")
    if adb("shell", "getprop", "ro.build.version.sdk") != "35":
        raise RuntimeError("Android API 版本不符")
    if (
        adb(
            "shell",
            "cmd",
            "package",
            "resolve-activity",
            "--brief",
            "-a",
            "android.intent.action.MAIN",
            "-c",
            "android.intent.category.LAUNCHER",
            "-p",
            PKG,
        ).splitlines()[-1]
        != MAIN
    ):
        raise RuntimeError("包启动入口不匹配")


def client(start):
    verify_package()
    result = {
        "avd": NAME,
        "version": "19.100.1",
        "abi": "arm64-v8a",
        "api": 35,
        "package": PKG,
        "offline_at_check": True,
        "battle_verified": False,
    }
    if start:
        log = adb(
            "shell",
            "am",
            "start",
            "-W",
            "-a",
            "android.intent.action.MAIN",
            "-c",
            "android.intent.category.LAUNCHER",
            "-n",
            MAIN,
            timeout=45,
        )
        stat = dict(line.split(": ", 1) for line in log.splitlines() if ": " in line)
        if stat.get("Status") != "ok":
            raise RuntimeError("客户端未启动：" + log[:240])
        result.update(launch=stat.get("LaunchState"), duration_ms=stat.get("TotalTime"))
    result["foreground"] = any(
        "topResumedActivity=" in line and MAIN in line
        for line in adb("shell", "dumpsys", "activity", "activities").splitlines()
    )
    if start and not result["foreground"]:
        raise RuntimeError("启动后未检测到国服界面，请检查模拟器窗口。")
    return result


def syntax(ndk):
    cc = ndk / "toolchains/llvm/prebuilt/darwin-x86_64/bin/clang"
    base = ROOT / "tools/clash-replay"

    def compile_one(abi, name, *options):
        cmd = [
            cc,
            "--target=" + abi + "-linux-android29",
            "-fsyntax-only",
            "-ferror-limit=1",
            *options,
            base / name,
        ]
        run = sp.run(cmd, check=False, capture_output=True, text=True, timeout=20)
        return {
            "exit": run.returncode,
            "diagnostic": next(
                (
                    line.replace(str(ROOT) + "/", "")
                    for line in run.stderr.splitlines()
                    if "error:" in line
                ),
                "",
            ),
        }

    checks = {}
    for abi in ("x86_64", "aarch64"):
        worker_flags = ["-DCLASH_EXTERNAL_BRIDGE"] if abi == "aarch64" else []
        checks[abi] = {
            "worker": compile_one(abi, "replay_worker.c", *worker_flags),
            "document_19.32.4": compile_one(
                abi, "replay_document.c", "-DCOC_CLIENT_BUILD=190032005"
            ),
            "document_19.100.1": compile_one(
                abi, "replay_document.c", "-DCOC_CLIENT_BUILD=191000001"
            ),
            "builtin_bridge_19.32.4": compile_one(
                abi, "standalone_replay.c", "-DCLASH_SIM_LIBRARY"
            ),
        }
    return {"ndk": ndk.name, "syntax_only": checks, "battle_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--ndk", type=Path, help="Syntax check both targets only; no emulator"
    )
    modes.add_argument(
        "--status",
        action="store_true",
        help="Check the running project AVD without launching",
    )
    modes.add_argument(
        "--start",
        action="store_true",
        help="Open only the installed unmodified client on the dedicated offline AVD",
    )
    args = parser.parse_args()
    child = None
    try:
        if args.start:
            print(
                "打开独立测试机，客户端启动不代表战斗已验证。不会代为同意条款、登录或联网。",
                file=sys.stderr,
                flush=True,
            )
            child = boot()
        report = syntax(args.ndk) if args.ndk else client(args.start)
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        if child:
            child.wait()
    except (RuntimeError, OSError, sp.SubprocessError, IndexError) as e:
        parser.exit(1, str(e) + "\n")
    except KeyboardInterrupt:
        if child and child.poll() is None:
            child.terminate()


if __name__ == "__main__":
    main()
