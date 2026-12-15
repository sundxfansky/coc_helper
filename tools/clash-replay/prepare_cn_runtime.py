"""Build a local CN input set. No executable adapter, client or fallback engine."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import arm_score as arm
from run_standalone import LIBRARIES, write_engine_assets

sys.path.insert(0, str(arm.ROOT / "tools/game-data"))
from inspect_scindex import inspect_index
from prepare_release import extract

APK_SHA256 = "446bdd8f30afa1b6c7100cda81ad9d2d572c3577c199928a99c3adc519a40920"
DEFAULT_NDK = Path.home() / "Library/Android/sdk/ndk/28.2.13676358"


def closure(graph, root="libg.so"):
    pending = [root]
    seen = set()
    while pending:
        name = pending.pop()
        if name not in seen:
            seen.add(name)
            pending.extend(dep for dep in graph[name] if dep in graph)
    return sorted(seen)


def inspect_libs(archive, folder, readelf):
    folder.mkdir()
    graph = {}
    for entry in archive.namelist():
        if not re.fullmatch(r"lib/arm64-v8a/lib[A-Za-z0-9_+.-]+\.so", entry):
            continue
        name = entry.split("/")[-1]
        lib = folder / name
        lib.write_bytes(archive.read(entry))
        arm.arm_elf(lib)
        dynamic = subprocess.check_output([readelf, "-d", lib], text=True, timeout=10)
        graph[name] = sorted(re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", dynamic))
    arm.require(
        len(graph) == 35 and arm.sha(folder / "libg.so") == arm.GAME_HASH,
        "Wrong ARM64 release",
    )
    return graph


def files_at(folder):
    return {
        p.relative_to(folder).as_posix(): arm.sha(p)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def prepare(apk, output, readelf, *, include_all=False):
    arm.require(not output.exists(), "Output already exists; use a new directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp, apk.open("rb") as stream:
        arm.require(
            hashlib.file_digest(stream, "sha256").hexdigest() == APK_SHA256, "Wrong APK"
        )
        root = Path(tmp)
        stage = root / "stage"
        bundle = root / "bundle"
        lib = bundle / "lib"
        lib.mkdir(parents=True)
        with ZipFile(stream) as z:
            meta = extract(z, stage, apk.name, "19.100.1", "191000001", APK_SHA256)
            arm.require(
                meta["content_root_sha1"] == arm.IDENTITY["content"]
                and meta["content_version"] == "19.100.1"
                and meta["csv_counts"] == {"logic": 194, "client": 46},
                "Wrong content or incomplete tables",
            )
            graph = inspect_libs(z, root / "stock", readelf)
            fp = json.loads((stage / "assets/fingerprint.json").read_bytes())
            hashes = {row["file"]: row["sha"] for row in fp["files"]}
            index = stage / "assets/logic/effects_logic.scindex"
            for item in [index, *sorted((stage / "assets").glob("*/*.csv"))]:
                key = item.relative_to(stage / "assets").as_posix()
                arm.require(
                    hashlib.sha1(item.read_bytes()).hexdigest() == hashes[key],
                    "Fingerprint mismatch: " + key,
                )
        needed = closure(graph)
        for name in sorted(graph) if include_all else needed:
            (root / "stock" / name).rename(lib / name)
        raw = stage / "raw_csv"
        manifest = json.loads((raw / "manifest.json").read_bytes())
        _, effects = inspect_index(index, {}, set())
        arm.require(len(effects) == 4689, "Unexpected effect index size")
        write_engine_assets(
            bundle / "assets", raw, manifest, effects, cn_191000001=True
        )
        for row in manifest["files"]:
            folder = "logic" if row["group"] == "logic" else "csv"
            arm.require(
                arm.sha(bundle / "assets" / folder / Path(row["path"]).name)
                == row["sha256"],
                "Changed input " + row["path"],
            )
        files = files_at(bundle)
        report = {
            "identity": arm.IDENTITY,
            "sourceSha256": APK_SHA256,
            "stockArm64Count": len(graph),
            "packagedEdges": {
                key: sorted(set(val) & graph.keys()) for key, val in graph.items()
            },
            "requiredByGame": needed,
            "upstreamX86Names": sorted(LIBRARIES),
            "decoded": meta["csv_counts"],
            "effectIds": len(effects),
            "indexSha256": arm.sha(index),
            "headerOnly": ["logic/decos.csv", "csv/particle_emitters.csv"],
            "files": files,
            "hasAdapter": False,
            "battleVerified": False,
        }
        (bundle / "inputs.json").write_text(json.dumps(report, indent=2) + "\n")
        bundle.rename(output)
        return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--readelf",
        type=Path,
        default=DEFAULT_NDK / "toolchains/llvm/prebuilt/darwin-x86_64/bin/llvm-readelf",
    )
    a = p.parse_args()
    info = prepare(a.apk, a.output, a.readelf)
    print(
        json.dumps(
            {k: v for k, v in info.items() if k not in ("files", "packagedEdges")},
            indent=2,
        )
    )
