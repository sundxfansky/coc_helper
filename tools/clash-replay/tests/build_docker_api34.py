"""Rebuild the local diagnostic Android userland from a pinned SDK system image."""

import hashlib
import os
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

SOURCE = Path(__file__).resolve().parents[1]
WORK = SOURCE.parents[1] / ".tools/docker-probe"
SYSTEM = WORK / "sdk/system-images/android-34/default/x86_64/system.img"
# Only valid for this SDK image: GPT super partition + first linear system extent.
SYSTEM_SHA = "cebcc7a69782898f6bc28372eb17ada582d5f31cf851180e39a5561917b6b998"
OFFSET = (4096 + 2048) * 512
CONFIG = """# Local Docker diagnostic only. The offline SDK image has no boot-generated linker configuration.
dir.probe = /probe
dir.probe = /intl
dir.probe = /bridge
dir.probe = /data/local/tmp
[probe]
namespace.default.isolated = false
namespace.default.search.paths = /apex/com.android.runtime/lib64/bionic:/system/lib64:/apex/com.android.i18n/lib64
"""


def dump(directory, source, files):
    commands = []
    for name, dest in files:
        dest.parent.mkdir(parents=True, exist_ok=True)
        commands.append(f"dump /{name} {dest.relative_to(directory)}")
    env = dict(
        os.environ, DYLD_LIBRARY_PATH=f"{WORK}/ext/lib:/opt/homebrew/opt/gettext/lib"
    )
    subprocess.run(
        [WORK / "ext/sbin/debugfs", "-f", "-", source],
        env=env,
        cwd=directory,
        input="\n".join(commands) + "\n",
        text=True,
        stdout=subprocess.DEVNULL,
        check=True,
    )


def normalize(info):
    info.uid = info.gid = info.mtime = 0
    info.uname = info.gname = ""
    info.mode = 0o755 if info.isdir() or info.name.endswith("/linker64") else 0o644
    return info


def main():
    with SYSTEM.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SYSTEM_SHA:
            raise ValueError("Unexpected SDK image, cannot assume partition layout")
    names = [
        n
        for n in (SOURCE / "bionic-files.txt").read_text().splitlines()
        if n and not n.startswith("#")
    ]
    if any(
        not n.startswith(("system/lib64/", "apex/", "linkerconfig/"))
        or ".." in Path(n).parts
        or any(c.isspace() for c in n)
        for n in names
    ):
        raise ValueError("Invalid file list")
    image = f"{SYSTEM}?offset={OFFSET}"
    with TemporaryDirectory(dir=WORK) as temp:
        folder = Path(temp)
        root = folder / "root"
        for src, target, libs in [
            (
                "system/lib64",
                "apex/com.android.runtime/lib64/bionic",
                ["libc.so", "libdl.so", "libdl_android.so", "libm.so"],
            ),
            (
                "apex/com.android.i18n/lib64",
                "system/lib64",
                ["libbase.so", "libc++.so"],
            ),
        ]:
            (root / src).mkdir(parents=True, exist_ok=True)
            for lib in libs:
                (root / src / lib).symlink_to("/" + target + "/" + lib)
        for module in ("com.android.runtime", "com.android.i18n", "com.android.tzdata"):
            file = folder / (module + ".apex")
            dump(folder, image, [("system/apex/" + file.name, file)])
            with ZipFile(file) as package:
                payload = package.extract("apex_payload.img", folder)
            prefix = "apex/" + module + "/"
            dump(
                folder,
                payload,
                [
                    (n[len(prefix) :], root / n)
                    for n in names
                    if n.startswith(prefix) and not (root / n).is_symlink()
                ],
            )
        dump(
            folder,
            image,
            [
                (n, root / n)
                for n in names
                if n.startswith("system/") and not (root / n).is_symlink()
            ],
        )
        (root / "linkerconfig").mkdir()
        (root / "linkerconfig/ld.config.txt").write_text(CONFIG)
        for name in names:
            file = root / name
            if file.is_symlink():
                file = root / file.readlink().relative_to("/")
            if not file.is_file() or not file.stat().st_size:
                raise ValueError("Missing SDK file " + name)
            if name.endswith((".so", "/linker64")):
                with file.open("rb") as stream:
                    header = stream.read(20)
                if header[:6] != b"\x7fELF\x02\x01" or header[18:] != b"\x3e\x00":
                    raise ValueError("Not x86-64 ELF: " + name)
        out = folder / "api34.tar"
        with tarfile.open(out, "w") as archive:
            archive.add(root, arcname=".", filter=normalize)
        out.replace(WORK / "api34.tar")
        print(f"Android 14 x86-64: {len(names)} entries")


if __name__ == "__main__":
    main()
