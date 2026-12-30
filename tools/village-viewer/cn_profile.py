"""Read only numeric metadata from the user's local CN release. No native library loading."""

import csv
import hashlib
import json
from pathlib import Path

from preview import TYPES

HERE = Path(__file__).resolve().parent

CN_SOURCE = HERE.parents[1] / ".tools/CoC-CN-19.100.1"
APK_HASH = "446bdd8f30afa1b6c7100cda81ad9d2d572c3577c199928a99c3adc519a40920"


# Canonical serialization of the 57 supported records, not the full proprietary database.
PROFILE_HASH = "06c980e73aba8e8f607f816a2010172057d98ea72fe4e410a1effa7171fb1edf"
INTL_PROFILE_HASHES = {
    "190032019": "c68250166b77a627864293f5540c48f9d75752fafcb4f1106e449f9f2d0805df",
    "190032022": "b21fc6f29a6321d4cab44f71c47a9b7930b2d04fb34ef3a775d00e4bc229ccf5",
}


def check_source(source):
    if (
        source.get("apk_sha256") != APK_HASH
        or source.get("apk_version") != "19.100.1"
        or source.get("apk_version_code") != "191000001"
        or source.get("content_version") != "19.100.1"
        or source.get("content_root_sha1") != "987e450d4f69862aa502218c340a8359bb6500f2"
    ):
        raise ValueError("国服数据库来源不匹配")


def serialize(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()


def check_international(source):
    from game_version import INTL_RELEASES, input_source

    if not any(source == input_source(release) for release in INTL_RELEASES):
        raise ValueError("国际服数据库来源不匹配")


def compile_profile(db=CN_SOURCE / "game_database", *, international=False):
    manifest = json.loads((db / "manifest.json").read_bytes())
    provenance = manifest["provenance"]
    (check_international if international else check_source)(provenance)
    return candidate_profile(db, provenance)


def candidate_profile(db, expected_source):
    """Compile for offline comparison only. Runtime readers still enforce release pins."""
    provenance = json.loads((db / "manifest.json").read_bytes())["provenance"]
    if provenance != expected_source:
        raise ValueError("候选数据库来源不匹配")
    entries = {}
    for gid, style in TYPES.items():
        key = style["name"]
        if key == "EmptyHeroFlag":
            continue
        trap = style["kind"] == "trap"
        folder = db / ("traps" if trap else "buildings")
        (path,) = folder.glob(gid + "-*.json")
        entity = json.loads(path.read_bytes())
        ident = entity["identity"]
        rows = [r["raw_fields"] for r in entity["rows"]]
        if (
            ident["global_id"] != int(gid)
            or ident["name"] != key
            or entity["provenance"]["apk_sha256"] != provenance["apk_sha256"]
        ):
            raise ValueError(f"数据类型不匹配: {key}")
        if (int(rows[0]["Width"]), int(rows[0]["Height"])) != (
            style["width"],
            style["height"],
        ):
            raise ValueError(f"数据占地不匹配: {key}")
        hp, minimum = [], []
        for level, row in enumerate(rows, 1):
            if int(row["Level" if trap else "BuildingLevel"]) != level:
                raise ValueError(key)
            health = None if trap else int(row["Hitpoints"])
            if not trap and health <= 0:
                raise ValueError(key)
            hp.append(health)
            # Never inherit a missing prerequisite. Only explicit rows establish a default.
            minimum.append(int(row["TownHallLevel"]) if row["TownHallLevel"] else None)
        entries[key] = {
            "id": int(gid),
            "kind": style["kind"],
            "hp": hp,
            "minimum": minimum,
        }
    return {"source": provenance, "entries": entries}


def read_profile(path):
    return parse_profile(path.read_bytes())


def parse_profile(raw, *, international=False):
    data = json.loads(raw)
    (check_international if international else check_source)(data["source"])
    if set(data["entries"]) != {v["name"] for v in TYPES.values()} - {"EmptyHeroFlag"}:
        raise ValueError("配置条目不完整")
    data["digest"] = hashlib.sha256(serialize(data)).hexdigest()
    expected = INTL_PROFILE_HASHES[data["source"]["apk_version_code"]] if international else PROFILE_HASH
    if data["digest"] != expected:
        raise ValueError("配置数值与已核验的版本不一致")
    return data


def audit_troops(destination):
    from armies import is_camp_troop

    counts = 0
    with destination.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "国服 ID",
                "表内名称",
                "原始行数",
                "主村兵营筛选",
                "首行人口",
                "首行生命值",
                "末行生命值",
                "末行 DPS",
            ]
        )
        for p in sorted((CN_SOURCE / "game_database/troops").glob("*.json")):
            entity = json.loads(p.read_bytes())
            if entity["provenance"]["apk_sha256"] != APK_HASH:
                raise ValueError(p)
            rows = entity["rows"]
            first = rows[0]["raw_fields"]
            last = rows[-1]["raw_fields"]
            camp = is_camp_troop(first)
            counts += int(camp)
            writer.writerow(
                [
                    entity["identity"]["global_id"],
                    entity["identity"]["name"],
                    len(rows),
                    int(camp),
                    first["HousingSpace"],
                    first["Hitpoints"],
                    last["Hitpoints"],
                    last["DPS"],
                ]
            )
    return counts


if __name__ == "__main__":
    out = HERE.parents[1] / "macos/builds/cn"
    out.mkdir(exist_ok=True, parents=True)
    data = compile_profile()
    raw = serialize(data)
    parse_profile(raw)
    (out / "profile.json").write_bytes(raw)
    print(
        "匹配类型",
        len(data["entries"]),
        "兵营筛选通过",
        audit_troops(out / "国服兵种核对.csv"),
    )
