#!/usr/bin/env python3
"""Rebuild the CN data tables from a local release. Never install or execute the APK."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS / "clash-replay"))
sys.path.insert(0, str(TOOLS / "village-viewer"))
from prepare_game import prepare_database
from prepare_release import copy_entry
from decode_logic import decode_file
from cn_profile import APK_HASH


def import_cn(apk_path, output):
    if output.exists():
        raise FileExistsError(f"Choose a fresh directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with apk_path.open("rb") as stream, TemporaryDirectory(dir=output.parent) as tmp:
        identity = hashlib.file_digest(stream, "sha256").hexdigest()
        if identity != APK_HASH:
            raise ValueError("Expected the supported CN 19.100.1 APK")
        stage = Path(tmp)
        with ZipFile(stream) as apk:
            names = apk.namelist()
            if len(names) != len(set(names)):
                raise ValueError("Duplicate APK members")
            fp = json.loads(
                copy_entry(apk, "assets/fingerprint.json", stage).read_bytes()
            )
            if (
                fp["version"] != "19.100.1"
                or fp["sha"] != "987e450d4f69862aa502218c340a8359bb6500f2"
            ):
                raise ValueError("CN content identity mismatch")
            tables = {
                f["file"]: f["sha"]
                for f in fp["files"]
                if re.fullmatch(r"logic/[A-Za-z0-9_]+\.csv", f["file"])
            }
            if len(tables) != 194:
                raise ValueError("Unexpected CN logic table count")
            for name, digest in sorted(tables.items()):
                p = copy_entry(apk, "assets/" + name, stage)
                if hashlib.sha1(p.read_bytes()).hexdigest() != digest:
                    raise ValueError(f"Bad fingerprint: {name}")
                decode_file(p, stage / "decoded/logic")
        prepare_database(
            stage,
            provenance=dict(
                apk_version="19.100.1",
                apk_version_code=191000001,
                apk_sha256=identity,
                content_version=fp["version"],
                fingerprint_sha=fp["sha"],
            ),
        )
        db = stage / "game_database"
        manifest = json.loads((db / "manifest.json").read_bytes())
        if (
            manifest["counts"]["tables"],
            manifest["counts"]["physical_rows"],
            manifest["counts"]["entities"],
        ) != (194, 52255, 22888):
            raise ValueError("Incomplete database")
        db.rename(output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, required=True, help="New game_database directory"
    )
    args = parser.parse_args()
    try:
        print(import_cn(args.apk, args.output)["counts"])
    except (ValueError, OSError) as error:
        parser.error(str(error))
