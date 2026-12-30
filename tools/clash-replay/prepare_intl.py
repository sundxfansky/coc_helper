"""Prepare pinned international data and worker inputs from a local APK."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from arm_score import ROOT, require, sha
from prepare_game import extract, inspect_index, prepare_database
from run_standalone import LIBRARIES, write_engine_assets

sys.path.insert(0, str(ROOT / "tools/village-viewer"))
from cn_profile import compile_profile, parse_profile, serialize
from game_version import INTL_RELEASES

# The separate ARM probe in tests/check_intl.py still targets 19.32.18.
# The importer below selects a version by its exact APK digest.
OUTPUT = ROOT / ".tools/intl-inputs/190032019"
ARM_HASH = "ff8fbc5eb2b828334834ff2ca32c87e80a79cd97b5b63063001dba5a3c165ff7"
X86_HASH = "ac73e586a6f0fccf8d4e70eb0145eec00e41247b49badbec3ade8ea2f7979dc1"
LIBG_HASHES = {
    190032019: (ARM_HASH, X86_HASH),
    190032022: (
        "fe2f715a0e2239afec39e9132010c2353bee117614ad9ccf2e98adbb339a72ff",
        "2e915c2921e63705d5abc1b19aa49f85a1026167fafb2ee658288391c1ad4f70",
    ),
}
BY_APK = {release["apk_sha256"]: release for release in INTL_RELEASES}


def prepare(apk, output=None):
    digest = sha(apk)
    require(digest in BY_APK, "Expected a pinned international APK")
    release = BY_APK[digest]
    code = release["apk_version_code"]
    if output is None:
        output = ROOT / ".tools/intl-inputs" / str(code)
    require(not output.exists() and not output.is_symlink(), "Use a new directory, not an existing release")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp, apk.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == digest, "APK changed during import")
        stage = Path(tmp) / "stage"
        dest = Path(tmp) / "inputs"
        dest.mkdir()
        with ZipFile(stream) as archive:
            meta = extract(
                archive,
                stage,
                apk.name,
                release["apk_version"],
                str(code),
                digest,
            )
            require(
                meta["content_version"] == release["content_version"]
                and meta["content_root_sha1"] == release["fingerprint_sha"]
                and meta["csv_counts"] == {"logic": 95, "client": 26},
                "Content mismatch",
            )
            fingerprint = json.loads((stage / "assets/fingerprint.json").read_bytes())
            hashes = {row["file"]: row["sha"] for row in fingerprint["files"]}
            index = stage / "assets/logic/effects_logic.scindex"
            for item in [index, *sorted((stage / "assets").glob("*/*.csv"))]:
                key = item.relative_to(stage / "assets").as_posix()
                require(
                    hashlib.sha1(item.read_bytes()).hexdigest() == hashes[key],
                    "Fingerprint mismatch: " + key,
                )
            libs = {}
            for abi, expected in zip(("arm64-v8a", "x86_64"), LIBG_HASHES[code], strict=True):
                folder = dest / "lib" / abi
                folder.mkdir(parents=True)
                for name in LIBRARIES:
                    target = folder / name
                    target.write_bytes(archive.read("lib/" + abi + "/" + name))
                    libs[target.relative_to(dest).as_posix()] = sha(target)
                require(sha(folder / "libg.so") == expected, "Wrong library for " + abi)
        _, effects = inspect_index(index, {}, set())
        raw = stage / "raw_csv"
        manifest = json.loads((raw / "manifest.json").read_bytes())
        write_engine_assets(dest / "assets", raw, manifest, effects)
        prepare_database(stage, provenance=release)
        db = dest / "game_database"
        (stage / "game_database").rename(db)
        data = json.loads((db / "manifest.json").read_bytes())
        counts = data["counts"]
        require(
            (counts["tables"], counts["entities"], counts["physical_rows"])
            == (95, 8715, 22129),
            "Incomplete international database",
        )
        profile = serialize(compile_profile(db, international=True))
        parsed = parse_profile(profile, international=True)
        (dest / "profile.json").write_bytes(profile)
        files = {
            **libs,
            **{
                p.relative_to(dest).as_posix(): sha(p)
                for p in sorted((dest / "assets").glob("*/*.csv"))
            },
        }
        report = {
            "package": "com.supercell.clashofclans",
            "source": data["provenance"],
            "counts": counts,
            "decoded": meta["csv_counts"],
            "effectIds": len(effects),
            "headerOnly": ["logic/decos.csv", "csv/particle_emitters.csv"],
            "profile": parsed["digest"],
            "matchedTypes": len(parsed["entries"]),
            "files": files,
            "changedFrom19324": sorted(
                n for n, h in LIBRARIES.items() if libs["lib/x86_64/" + n] != h
            ),
            "nativeBattleVerified": False,
        }
        (dest / "inputs.json").write_text(json.dumps(report, indent=2) + "\n")
        dest.rename(output)
        return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    info = prepare(args.apk, args.output)
    print(json.dumps({k: v for k, v in info.items() if k != "files"}, indent=2))
