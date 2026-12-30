"""Build the two Linux/amd64 images and export a private offline VPS installer."""

import argparse
import gzip
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

import bundle

ROOT = bundle.ROOT
sys.path.insert(0, str(ROOT / "tools/village-viewer"))
from app_version import source_version

FOLDER = "COCHelper-VPS-19.32.21-amd64"
ARCHIVE = FOLDER + ".tar"
IMAGES = ("cochelper-viewer:19.32.21", "cochelper-gateway:19.32.21")


def save_images(path):
    for image in IMAGES:
        platform = subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", image],
            text=True,
        ).strip()
        bundle.require(platform == "linux/amd64", f"Expected Linux amd64, got {platform} for {image}")
    with subprocess.Popen(["docker", "image", "save", *IMAGES], stdout=subprocess.PIPE) as process:
        with gzip.open(path, "xb", compresslevel=1) as output:
            shutil.copyfileobj(process.stdout, output, 1024 * 1024)
        if process.wait():
            raise RuntimeError("docker image save failed")


def export(target, *, build=True):
    runtime = bundle.regular(ROOT / bundle.NAME)
    bundle.require(not target.exists(), f"File exists: {target}. Choose a new --output path.")
    if build:
        identity = source_version()
        subprocess.run(["docker", "compose", "build", "viewer", "gateway"], cwd=ROOT, check=True,
                       env={**os.environ, "COCHELPER_APP_VERSION": identity["appVersion"],
                            "COCHELPER_REVISION": identity["revision"]})
    with TemporaryDirectory(dir=target.parent) as tmp:
        work = Path(tmp)
        images = work / "images.tar.gz"
        save_images(images)
        files = {
            "compose.yaml": ROOT / "compose.yaml",
            "start.sh": ROOT / "tools/deploy/start_vps.sh",
            images.name: images,
            bundle.NAME: runtime,
        }
        checks = work / "SHA256SUMS"
        checks.write_text("".join(f"{bundle.digest(p)}  {name}\n" for name, p in files.items()))
        files[checks.name] = checks
        archive = work / "private.tar"
        with tarfile.open(archive, "x") as tar:
            directory = tarfile.TarInfo(FOLDER)
            directory.type, directory.mode = tarfile.DIRTYPE, 0o700
            tar.addfile(directory)
            for name, path in files.items():
                entry = tarfile.TarInfo(f"{FOLDER}/{name}")
                entry.size = bundle.regular(path).stat().st_size
                entry.mode = 0o700 if name == "start.sh" else 0o600
                with path.open("rb") as data:
                    tar.addfile(entry, data)
        archive.chmod(0o600)
        os.link(archive, target)
    print(f"{target} ({target.stat().st_size / 2**20:.1f} MiB)\nSHA-256 {bundle.digest(target)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ARCHIVE)
    parser.add_argument("--use-built-images", action="store_true",
                        help="Reuse already built and tested images from this Docker daemon")
    args = parser.parse_args()
    export(args.output.resolve(), build=not args.use_built_images)
