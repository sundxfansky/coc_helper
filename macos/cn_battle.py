"""CN 191000001 and international 190032019 input adapter and offline model runner. Never a native score source."""

import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/clash-replay"), str(ROOT / "tools/village-viewer")]
import arm_score as arm
import cn_profile

OUT = arm.OUT / "model-191000001"
INPUTS = ROOT / ".tools/cn-inputs/191000001"
PROFILE = arm.OUT.parent / "profile.json"
CHARACTERS = "assets/logic/characters.csv"
CHAR_SHA = "1d80e8157aff798d71aeb009e083c9a9a7a39aaeae3112fd693cc08ba4da0e67"
FORMAT = "cn-model-191000001/v1"
INTL_OUT = ROOT / "macos/builds/intl/model-190032019"
INTL_INPUTS = ROOT / ".tools/intl-inputs/190032019"
INTL_FORMAT = "intl-model-190032019/v1"
INTL_CHAR_SHA = "4045c598bd042f4e190629026ebc19e5e0c60979eaaf0b9e1ed65479fb57507f"


def intl_tables(inputs=INTL_INPUTS):
    from game_version import INTL_190032019 as release

    meta = json.loads((inputs / "inputs.json").read_bytes())
    cn_profile.check_international(meta["source"])
    data = (inputs / CHARACTERS).read_bytes()
    arm.require(
        meta["package"] == "com.supercell.clashofclans"
        and meta["files"][CHARACTERS]
        == hashlib.sha256(data).hexdigest()
        == INTL_CHAR_SHA,
        "Wrong 190032019 source or characters.csv",
    )
    profile = cn_profile.parse_profile(
        (inputs / "profile.json").read_bytes(), international=True
    )
    identity = {
        "package": meta["package"],
        "build": release["apk_version_code"],
        "abi": "arm64-v8a",
        "content": release["fingerprint_sha"],
    }
    return compile_tables(data, profile, identity)


# Direct deployments only. No summons, special variants or healers.
TROOPS = {
    "Barbarian",
    "Archer",
    "Giant",
    "Goblin",
    "Balloon",
    "Wizard",
    "Dragon",
    "PEKKA",
    "Minion",
    "Hog Rider",
    "Valkyrie",
    "Bowler",
}
UNSUPPORTED = {
    "Archer Queen Altar",
    "Barbarian King Altar",
    "Eagle Artillery",
    "Firecracker Tower",
    "Guardian Building",
    "Spiky Tower",
    "Squad Barracks",
}


def tables(inputs=INPUTS, profile=PROFILE):
    meta = json.loads((inputs / "inputs.json").read_bytes())
    data = (inputs / CHARACTERS).read_bytes()
    arm.require(
        arm.same_build(meta)
        and meta["sourceSha256"] == cn_profile.APK_HASH
        and meta["files"][arm.GAME] == arm.GAME_HASH
        and meta["files"][CHARACTERS] == hashlib.sha256(data).hexdigest() == CHAR_SHA,
        "Wrong 191000001 source or characters.csv",
    )
    return compile_tables(data, cn_profile.read_profile(profile), arm.IDENTITY)


def compile_tables(data, profile, identity):
    entries = profile["entries"]
    objects = {}
    for key, row in entries.items():
        if key in UNSUPPORTED:
            continue
        name = {"Siege Workshop": "Workshop", "BOBs Hut": "BobsHut"}.get(
            key, key.replace(" ", "").replace("-", "")
        )
        objects[row["id"]] = {
            row["kind"]: name,
            "hp": row["hp"],
            "minimum": row["minimum"],
        }
    troops = {}
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    next(rows)  # column types
    unit = None
    for row in rows:
        if row["Name"]:
            unit = None
            if row["Name"] in TROOPS:
                name = row["Name"].replace(" ", "")
                unit = {
                    "troop": "Pekka" if name == "PEKKA" else name,
                    "space": int(row["HousingSpace"]),
                    "attack_ms": int(row["AttackSpeed"]),
                    "levels": [],
                }
                troops[int(row["GlobalID"])] = unit
        if unit is not None:
            hp, dps = int(row["Hitpoints"]), int(row["DPS"])
            arm.require(
                int(row["VisualLevel"]) == len(unit["levels"]) + 1
                and min(hp, dps) > 0
                and (
                    not row["AttackSpeed"]
                    or int(row["AttackSpeed"]) == unit["attack_ms"]
                ),
                "Unsupported troop level",
            )
            unit["levels"].append([hp, dps])
    arm.require(len(troops) == len(TROOPS), "Missing troop data")
    return {
        "objects": objects,
        "troops": troops,
        "identity": identity.copy(),
        "profileSha256": profile["digest"],
        "charactersSha256": hashlib.sha256(data).hexdigest(),
    }


def example(
    layout=0,
    troop=4000008,
    level=12,
    count=12,
    side="west",
    village=None,
    *,
    international=False,
):
    """Generate a user-editable project document, not a vendor replay."""
    import offline_host as host

    previous = host.CN
    try:
        host.CN = (
            cn_profile.parse_profile(
                (INTL_INPUTS / "profile.json").read_bytes(), international=True
            )
            if international
            else cn_profile.read_profile(PROFILE)
        )
        catalog = intl_tables() if international else tables()
        return make_example(
            host,
            catalog,
            INTL_FORMAT if international else FORMAT,
            host.project(host.SAMPLES[layout])
            if village is None
            else json.loads(village.read_bytes()),
            troop,
            level,
            count,
            side,
        )
    finally:
        host.CN = previous


def make_example(host, catalog, fmt, project, troop, level, count, side):
    arm.require(
        all(type(n) is int for n in (troop, level, count))
        and side in ("west", "east", "north", "south"),
        "Invalid deployment parameters",
    )
    arm.require(
        host.CN and host.CN["digest"] == catalog["profileSha256"],
        "Model profile mismatch",
    )
    scene = host.edited(project)
    arm.require(scene["generation"]["target_town_hall_level"] == 18, "Expected TH18")
    host.cn_hp(project)
    troop_row = catalog["troops"].get(troop)
    arm.require(
        troop_row
        and 1 <= level <= len(troop_row["levels"])
        and 0 < count * troop_row["space"] <= 400,
        "Unsupported troop, level or model housing",
    )
    groups = {"buildings": [], "traps": []}
    for index, item in enumerate(project["boards"][0]["items"]):
        if item["key"] == "EmptyHeroFlag":
            continue
        row = host.CN["entries"][item["key"]]
        x, y = item["x"] + 3, item["y"] + 3
        obj = {
            "data": row["id"],
            "id": 500000000 + index,
            "lvl": item["level"] - 1,
            "x": x,
            "y": y,
        }
        angle = host.ANGLES.get((item["key"], x, y))
        if angle:
            obj["direction"] = angle
        groups["traps" if row["kind"] == "trap" else "buildings"].append(obj)
    commands = []
    for i in range(count):
        x, y = 1, 8 + i * 33 // max(count - 1, 1)
        if side == "east":
            x = 49 - x
        if side == "north":
            x, y = y, x
        if side == "south":
            x, y = y, 49 - x
        commands.append(
            {
                "ct": 7962,
                "c": {
                    "base": {"t": i * 10},
                    "d": troop,
                    "x": x * 512 + 256,
                    "y": y * 512 + 256,
                    "a": False,
                    "s": 0,
                },
            }
        )
    return {
        "format": fmt,
        "identity": catalog["identity"].copy(),
        "level": groups,
        "defender": {"town_hall_lvl": 17},
        "attacker": {
            "units": [{"id": troop, "cnt": count}],
            "unit_upgrades": [{"id": troop, "cnt": level - 1}],
        },
        "cmd": commands,
        "sampleSteps": [0, 1, *range(10, 1001, 10)],
    }


def run(doc, *, international=False):
    p = subprocess.run(
        [INTL_OUT / "intl-model" if international else OUT / "cn-model", "cn-model"],
        input=arm.encode_document(doc),
        capture_output=True,
        timeout=15,
        check=False,
    )
    if p.returncode:
        raise ValueError(
            p.stderr.decode(errors="replace").strip() or f"worker exit {p.returncode}"
        )
    result = json.loads(p.stdout)
    arm.require(
        result["nativeCN"] is False
        and result["format"] == (INTL_FORMAT if international else FORMAT),
        "Unexpected model",
    )
    arm.check_score(result)
    return result


@contextmanager
def android(serial, adb=arm.DEFAULT_ADB, *, international=False):
    folder = INTL_OUT if international else OUT
    name = (INTL_FORMAT if international else FORMAT).split("/")[0]
    worker = folder / "arm64-v8a/replay-worker"
    provider = folder / arm.PROVIDER
    arm.arm_elf(provider)
    with arm.staged_android(
        adb, serial, worker, folder, {arm.PROVIDER: arm.sha(provider)}
    ) as (prefix, base, exe):
        command = [
            *prefix,
            "shell",
            "-T",
            "env",
            "LD_LIBRARY_PATH=" + base + "/lib",
            exe,
            "--score-only",
        ]
        with arm.ReplayPool(
            1, worker_command=[*command, name, "compiled-tables"]
        ) as pool:
            arm.require(
                pool.score_only and not pool.live_available,
                "Expected a model score worker",
            )
            yield pool, command


def run_android(pool, doc, *, international=False):
    row = pool.run(doc)
    result = row.get("modelReport")
    arm.require(
        row.get("nativeCN") is False
        and isinstance(result, dict)
        and result.get("nativeCN") is False
        and result.get("format") == (INTL_FORMAT if international else FORMAT)
        and row["stepMs"] == result["stepMs"] == 100,
        "Missing model metadata",
    )
    arm.require(
        arm.check_score(row) == arm.check_score(result)
        and row["commandCount"] == result["commandCount"]
        and row["pendingCommands"] == result["pendingCommands"]
        and row["scoreFinalized"] is result["scoreFinalized"] is True,
        "C ABI result mismatch",
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--intl",
        action="store_true",
        help="Use only international 190032019 tables and model",
    )
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("tables")
    ex = sub.add_parser("example")
    source = ex.add_mutually_exclusive_group()
    source.add_argument("--layout", type=int, choices=[0, 1], default=0)
    source.add_argument("--village", type=Path, help="TH18 editor project JSON")
    ex.add_argument(
        "--side", choices=["west", "east", "north", "south"], default="west"
    )
    ex.add_argument("--troop", type=int, default=4000008)
    ex.add_argument("--level", type=int, default=12)
    ex.add_argument(
        "--count", type=int, choices=range(1, 401), metavar="1..400", default=12
    )
    runner = sub.add_parser("run")
    runner.add_argument("file", type=Path)
    runner.add_argument(
        "--serial", help="Dedicated offline ARM64 emulator; otherwise run on Mac"
    )
    args = vars(parser.parse_args())
    mode = args.pop("mode")
    international = args.pop("intl")
    if mode == "tables":
        result = intl_tables() if international else tables()
        folder = INTL_OUT if international else OUT
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "tables.json").write_text(
            json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n"
        )
        print(f"{len(result['objects'])} objects, {len(result['troops'])} troops")
        return
    if mode == "example":
        result = example(**args, international=international)
    elif args["serial"]:
        with android(args["serial"], international=international) as (pool, _):
            result = run_android(
                pool, args["file"].read_bytes(), international=international
            )
    else:
        result = run(args["file"].read_bytes(), international=international)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError, arm.SimulationError) as e:
        sys.exit(str(e))
