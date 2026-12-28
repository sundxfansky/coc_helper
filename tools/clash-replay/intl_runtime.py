"""Local Docker runner for the pinned international 19.32.18 Android release."""

import json
import platform
import subprocess
from pathlib import Path

from clash_sim import build_worker
from portable_runtime import PORTABLE, digest, verify_portable
from linux_runtime import DEFAULT_LINKER, docker_amd64_image, docker_amd64_options

SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parents[1]
WORK = ROOT / ".tools/docker-probe"
INPUT = ROOT / ".tools/intl-inputs/190032019"
BRIDGE = ROOT / "macos/builds/nathannt"
BUILD = 190032019
# The container build removes the host-specific compiler comment with NDK r28c.
CONTAINER_BRIDGE_SHA256 = "4ced4bfc50abf4343cd4d1dce56a071ebc88606e2ad70d0d79c51e5ae6989676"
NATIVE = BRIDGE / str(BUILD)
NDK = Path.home() / "Library/Android/sdk/ndk/28.2.13676358"


def verify_inputs():
    manifest = INPUT / "inputs.json"
    if (
        digest(manifest)
        != "8b7245e18d807dc52be2a7c36a0c72a26a816c063988a89ae67b4c08ffc4a703"
    ):
        raise ValueError("Unexpected local release manifest")
    info = json.loads(manifest.read_bytes())
    checks = {
        name: sha
        for name, sha in info["files"].items()
        if name.startswith(("lib/x86_64/", "assets/"))
    }
    actual = set()
    for folder in (INPUT / "lib/x86_64", INPUT / "assets"):
        for path in (folder, *folder.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink {path}")
            if path.is_file():
                actual.add(path.relative_to(INPUT).as_posix())
    if actual != set(checks):
        raise ValueError("Unexpected or missing runtime inputs")
    for name, sha in checks.items():
        if digest(INPUT / name) != sha:
            raise ValueError("Changed input " + name)
    return info["source"], len(checks)


def docker_command(bridge):
    docker, image = docker_amd64_image(WORK / "api34.tar")
    command = docker_amd64_options(docker)
    mounts = [
        (bridge, "/bridge"),
        (INPUT / "lib/x86_64", "/intl"),
        (INPUT / "assets", "/assets"),
    ]
    if bridge == BRIDGE:
        mounts.append((WORK / "bin", "/probe"))
    for path, target in mounts:
        command.extend(["--mount", f"type=bind,src={path},dst={target},readonly"])
    command.extend(
        [
            "--env",
            "LD_LIBRARY_PATH=/bridge:/intl",
            "--entrypoint",
            str(DEFAULT_LINKER),
            image,
        ]
    )

    return command, image


def compile_worker(ndk):
    build_worker(NATIVE, ndk=ndk, client_build=BUILD)
    # Build the identity probe with the same NDK, without relying on old binaries.
    clang = Path(ndk) / "toolchains/llvm/prebuilt/darwin-x86_64/bin/clang"
    subprocess.run(
        [
            clang,
            "--target=x86_64-linux-android29",
            "-O2",
            SOURCE / "tests/docker_bridge_build.c",
            f"-L{NATIVE}",
            "-lclash_sim",
            "-o",
            NATIVE / "bridge-build",
        ],
        check=True,
        timeout=60,
    )


def prepare_worker(ndk=NDK, *, allow_portable=False, in_container=False):
    source, count = verify_inputs()
    directory = NATIVE
    adapter = None
    if in_container:
        if platform.system() != "Linux" or platform.machine() != "x86_64":
            raise RuntimeError("The packaged viewer requires Linux x86_64")
        directory = ROOT / PORTABLE
        verify_portable(directory)
        # The read-only runtime volume supplies the exact paths used by docker_command.
        # Never expose the Docker socket or inherit the server environment in the worker.
        for path, target in (
            (directory, "/bridge"),
            (INPUT / "lib/x86_64", "/intl"),
            (INPUT / "assets", "/assets"),
        ):
            if not path.samefile(target):
                raise RuntimeError(f"Unexpected runtime mount: {target}")
        # A release can update the adapter without replacing the read-only resource ZIP.
        libraries = "/bridge:/intl"
        packaged = ROOT / "native-bridge"
        if packaged.exists() or packaged.is_symlink():
            adapter = packaged / "libclash_sim.so"
            if (packaged.is_symlink() or adapter.is_symlink() or not adapter.is_file()
                    or digest(adapter) != CONTAINER_BRIDGE_SHA256):
                raise ValueError("Unexpected packaged adapter")
            libraries = f"{packaged}:{libraries}"
        command = ["env", "-i", f"LD_LIBRARY_PATH={libraries}", str(DEFAULT_LINKER)]
        image = "local-api34"
    elif allow_portable and not Path(ndk).is_dir() and (ROOT / PORTABLE).exists():
        directory = ROOT / PORTABLE
        verify_portable(directory)
    else:
        compile_worker(ndk)
    if not in_container:
        command, image = docker_command(directory)
    identity = json.loads(
        subprocess.check_output([*command, "/bridge/bridge-build"], timeout=45)
    )
    if identity != {
        "kernel": "Linux",
        "machine": "x86_64",
        "bridgeBuild": int(source["apk_version_code"]),
    }:
        raise RuntimeError(f"Unexpected bridge or guest {identity}")
    return [*command, "/bridge/replay-worker", "/intl/libg.so", "/assets"], {
        "source": source,
        "guest": identity,
        "inputsChecked": count,
        "inputsSha256": digest(INPUT / "inputs.json"),
        "image": image,
        "bridgeSha256": digest(adapter or directory / "libclash_sim.so"),
        "workerSha256": digest(directory / "replay-worker"),
        "engineSha256": digest(INPUT / "lib/x86_64/libg.so"),
    }
