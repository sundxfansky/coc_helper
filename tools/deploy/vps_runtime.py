"""Import a trusted private 19.32.21 ZIP into a dedicated Docker volume."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

import bundle
from bundle import digest, require, verify_portable

PUBLISHED_ARCHIVE = "4df7de78aa68c232d29a2ac425ad9a0edcfad27190970fb6a47910879ea36bec"


def android_files(stage, *, install):
    # The SDK archive uses absolute Android symlinks. Keep their targets inside
    # this release so the Linux host's own libraries can never be selected.
    path = stage / bundle.IMAGE
    require(digest(path) == bundle.IMAGE_SHA, "Unexpected Android API 34 archive")
    with tarfile.open(path, "r:") as archive:
        for member in archive:
            name = Path(member.name)
            if name == Path(".") and member.isdir():
                continue
            require(name.parts[0] in {"apex", "system", "linkerconfig"} and ".." not in name.parts,
                    f"Invalid SDK path: {name}")
            target = stage / name
            if member.issym():
                link = Path(member.linkname).relative_to("/")
                require(link.parts[0] in {"apex", "system"} and ".." not in link.parts,
                        f"Invalid SDK link: {name}")
                member = member.replace(linkname=os.path.relpath(link, name.parent))
            if install:
                archive.extract(member, stage, filter="data")
            elif member.issym():
                require(target.is_symlink() and str(target.readlink()) == member.linkname,
                        f"Changed SDK link: {name}")
            elif member.isdir():
                require(target.is_dir() and not target.is_symlink(), f"Missing SDK directory: {name}")
            else:
                with archive.extractfile(member) as stream:
                    expected = hashlib.file_digest(stream, "sha256").hexdigest()
                require(digest(bundle.regular(target)) == expected, f"Changed SDK file: {name}")


def install_runtime(source, volume, *, pinned=False):
    release = volume / "190032022"
    checksum = digest(bundle.regular(source))
    if pinned:
        require(checksum == PUBLISHED_ARCHIVE, "Wrong archive for the published runtime")
    require(not release.is_symlink(), "Invalid runtime directory")
    marker = "archive.sha256"
    if release.exists():
        require(not release.is_symlink() and (release / marker).read_text() == checksum,
                "The existing runtime is from a different ZIP. Use a new project volume.")
        bundle.validate(release, print)
        verify_portable(release / bundle.PORTABLE)
        android_files(release, install=False)
        print("Reusing verified 19.32.21 runtime")
        return

    # Publish the entire tree at once. A partial import must never become live.
    with TemporaryDirectory(dir=volume) as tmp:
        stage = Path(tmp)
        with ZipFile(source) as archive:
            bundle.unpack(archive, stage, lambda _: None)
        bundle.validate(stage, print)
        verify_portable(stage / bundle.PORTABLE)
        android_files(stage, install=True)
        (stage / marker).write_text(checksum)
        stage.chmod(0o755)
        stage.rename(release)
    print("Installed private 19.32.21 runtime")


def health():
    with urlopen("http://127.0.0.1:8795/health", timeout=10) as response:
        info = json.load(response)
    slots = info.get("liveSlots", 1)
    require(info.get("build") == 190032022 and info.get("version") == "19.32.21"
            and info.get("engine") == "libg" and info.get("live") is True
            and type(slots) is int and 1 <= slots <= 8
            and info.get("workers") == slots + 1 and info.get("runtime") == "docker",
            "Wrong or incomplete native viewer")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("install", "health"))
    parser.add_argument("--pinned", action="store_true", help="Require the published resource ZIP")
    args = parser.parse_args()
    if args.command == "install":
        install_runtime(Path("/input.zip"), Path("/data/local/tmp"), pinned=args.pinned)
    else:
        health()
