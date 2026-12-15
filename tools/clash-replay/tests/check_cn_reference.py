"""Read-only search for reference candidates in CN 191000001. Never export assets."""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from check_loader_budget import INPUTS, INPUTS_SHA256, arm
from prepare_cn_runtime import APK_SHA256

COMMAND = {
    "cmd",
    "cmds",
    "command",
    "commands",
    "commandstream",
    "deployments",
    "actions",
}
STARS = {"star", "stars", "starcount"}
DAMAGE = {
    "destruction",
    "destructionpercentage",
    "destructionpercent",
    "damagepercentage",
}
TICK = {"finaltick", "endtick", "lasttick"}


def normalized(keys):
    return {key.lower().replace("_", "").replace("-", "") for key in keys}


def signals(obj):
    """Count weak signals per file, but never combine disjoint objects into one score."""
    found = set()
    todo = [obj]
    while todo:
        node = todo.pop()
        if isinstance(node, list):
            todo.extend(node)
        elif isinstance(node, str) and node.lstrip().startswith(("{", "[")):
            try:
                todo.append(json.loads(node))
            except ValueError:
                pass
        elif isinstance(node, dict):
            todo.extend(node.values())
            keys = normalized(node)
            for label, options in [
                ("commands", COMMAND),
                ("stars", STARS),
                ("destruction", DAMAGE),
                ("tick", TICK),
                ("replay", {"replay", "replaydata"}),
            ]:
                if keys & options:
                    found.add(label)
            if keys & STARS and keys & DAMAGE and keys & TICK:
                found.add("scoreKeysTogether")
            if keys & COMMAND and {"attacker", "defender", "level"} <= keys:
                found.add("battleKeysTogether")
            if {"identity", "document", "result"} <= node.keys():
                found.add("envelope")
    return found


def scan_json(z):
    hashes = {
        row["file"]: row["sha"]
        for row in json.loads(z.read("assets/fingerprint.json"))["files"]
        if row["file"].lower().endswith(".json")
    }
    counts = Counter(
        dict.fromkeys(
            (
                "total",
                "fingerprintMatches",
                "parsed",
                "unparsed",
                "unparsedWithCommandOrTickLiteral",
                "commands",
                "replay",
                "stars",
                "destruction",
                "tick",
                "scoreKeysTogether",
                "battleKeysTogether",
                "envelope",
                "acceptedByReferenceParser",
            ),
            0,
        )
    )
    layouts = set()
    for item in z.infolist():
        if not item.filename.lower().endswith(".json"):
            continue
        counts["total"] += 1
        key = item.filename.removeprefix("assets/")
        raw = z.read(item)
        if key in hashes:
            arm.require(
                hashlib.sha1(raw).hexdigest() == hashes[key],
                "JSON fingerprint mismatch",
            )
            counts["fingerprintMatches"] += 1
        try:
            obj = json.loads(raw)
        except ValueError:
            counts["unparsed"] += 1
            # This lexical fallback cannot establish structure or validate a reference.
            literals = normalized(
                re.findall(r'"([A-Za-z_-]+)"\s*:', raw.decode("utf-8", "ignore"))
            )
            counts["unparsedWithCommandOrTickLiteral"] += bool(
                literals & (COMMAND | TICK)
            )
            continue
        counts["parsed"] += 1
        found = signals(obj)
        counts.update(found)
        if "destruction" in found and key.startswith("ui/"):
            counts["destructionInUi"] += 1
        if "stars" in found and key == "saved_npc_village.json":
            counts["starsInSavedNpcVillage"] += 1
        if (
            isinstance(obj, dict)
            and isinstance(obj.get("buildings"), list)
            and obj["buildings"]
        ):
            layouts.add(key)
        if "envelope" in found:
            try:
                arm.reference(raw)
            except (ValueError, TypeError, OverflowError):
                continue
            counts["acceptedByReferenceParser"] += 1
    counts["fingerprintEntriesNotInApk"] = len(hashes) - counts["fingerprintMatches"]
    counts["nonemptyBuildingLists"] = len(layouts)
    return counts, layouts


def grouped(rows):
    result = {}
    current = None
    for row in rows:
        if row["Name"]:
            arm.require(row["Name"] not in result, "Duplicate entity")
            current = result[row["Name"]] = []
        arm.require(current is not None, "Orphan continuation")
        current.append(row)
    return result


def inspect_tables(files, layouts):
    groups = {}
    tables = score_headers = command_headers = 0
    for path, digest in files.items():
        if not path.endswith(".csv"):
            continue
        raw = (INPUTS / path).read_bytes()
        arm.require(hashlib.sha256(raw).hexdigest() == digest, "Changed table")
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        keys = normalized(reader.fieldnames)
        tables += 1
        score_headers += bool(keys & STARS and keys & DAMAGE and keys & TICK)
        command_headers += bool(keys & COMMAND)
        if path in {
            "assets/logic/npcs.csv",
            "assets/csv/deploy_steps.csv",
            "assets/logic/k2_attack_trial_level.csv",
            "assets/csv/preview_scenarios.csv",
        }:
            next(reader)  # schema row
            groups[Path(path).stem] = grouped(reader)
    npcs = groups["npcs"]
    steps = groups["deploy_steps"]
    trials = groups["k2_attack_trial_level"]
    previews = groups["preview_scenarios"]
    scripted = {
        name: [r["DeploySteps"] for r in rows if r["DeploySteps"]]
        for name, rows in npcs.items()
        if any(r["DeploySteps"] for r in rows)
    }
    refs = [ref for seq in scripted.values() for ref in seq]

    def uses(seq, flag):
        return any(
            row[flag].lower() == "true" for ref in seq for row in steps.get(ref, [])
        )

    return {
        "verifiedTables": tables,
        "tablesWithScoreKeys": score_headers,
        "tablesWithCommandColumn": command_headers,
        "npcs": len(npcs),
        "scriptedNpcs": len(scripted),
        "withLayoutAndFixedArmy": sum(
            any(row["LevelFile"] in layouts for row in npcs[name])
            and any(row["FixedArmyUnitType"] for row in npcs[name])
            for name in scripted
        ),
        "stepReferences": len(refs),
        "distinctStepsReferenced": len(set(refs)),
        "unresolvedSteps": len(set(refs) - steps.keys()),
        "scriptsWithPause": sum(uses(s, "PauseGame") for s in scripted.values()),
        "scriptsWaitingForDestruction": sum(
            uses(s, "WaitUntilDestroyed") for s in scripted.values()
        ),
        "trials": len(trials),
        "trialsWithLayoutAndNpc": sum(
            rows[0]["Map"] in layouts and rows[0]["NpcBase"] in npcs
            for rows in trials.values()
        ),
        "trialsWithScriptedNpc": sum(
            rows[0]["NpcBase"] in scripted for rows in trials.values()
        ),
        "previews": len(previews),
        "previewsWithTimedUnitOrSpell": sum(
            any(
                (r["Character"] and r["CharacterTimeMS"])
                or (r["Spell"] and r["SpellTimeMS"])
                for r in rows
            )
            for rows in previews.values()
        ),
    }


def inspect(apk):
    manifest = (INPUTS / "inputs.json").read_bytes()
    arm.require(
        hashlib.sha256(manifest).hexdigest() == INPUTS_SHA256,
        "Unexpected input manifest",
    )
    meta = json.loads(manifest)
    arm.require(
        meta["identity"] == arm.IDENTITY and meta["sourceSha256"] == APK_SHA256,
        "Wrong release",
    )
    with apk.open("rb") as f:
        arm.require(
            hashlib.file_digest(f, "sha256").hexdigest() == APK_SHA256, "Unexpected APK"
        )
        with ZipFile(f) as z:
            counts, layouts = scan_json(z)
    return {
        "identity": arm.IDENTITY,
        "apkSha256": APK_SHA256,
        "inputsSha256": INPUTS_SHA256,
        "json": counts,
        "csv": inspect_tables(meta["files"], layouts),
        "nativeExecution": False,
        "battleVerified": False,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", required=True, type=Path)
    print(json.dumps(inspect(p.parse_args().apk), indent=2))
