"""Compare model traces across architectures, never against a vendor score."""

import argparse
import hashlib
import json
import subprocess
from copy import deepcopy
from functools import partial

import cn_battle as cn
from cn_battle import arm


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def cases(international=False):
    example = partial(cn.example, international=international)
    catalog = cn.intl_tables() if international else cn.tables()
    for i, (gid, unit) in enumerate(sorted(catalog["troops"].items())):
        for layout in range(2):
            level = 1 if layout == 0 else len(unit["levels"])
            n = min(36, 300 // unit["space"])
            yield (
                f"{layout}-{unit['troop']}-L{level}",
                example(
                    layout, gid, level, n, ["west", "north", "east", "south"][i % 4]
                ),
            )
    yield "dragon12", example()
    yield "dragon1", example(level=1)
    mixed = example()
    mixed["attacker"]["units"] = [{"id": 4000008, "cnt": 6}, {"id": 4000003, "cnt": 6}]
    mixed["attacker"]["unit_upgrades"].append({"id": 4000003, "cnt": 3})
    for c in mixed["cmd"][1::2]:
        c["c"]["d"] = 4000003
    yield "mixed", mixed


def invalid(international=False):
    example = partial(cn.example, international=international)
    other = example()
    other["format"] = cn.FORMAT if international else cn.INTL_FORMAT
    yield "wrongRegionFormat", other
    for name, path, value in [
        ("wrongBuild", ["identity", "build"], 190032005),
        ("unexpectedScore", ["result"], {"stars": 3}),
        ("coordinate", ["cmd", 0, "c", "y"], 25600),
        ("duplicateTick", ["cmd", 1, "c", "base", "t"], 0),
        ("unknownCommand", ["cmd", 0, "ct"], 0),
        ("overspend", ["attacker", "units", 0, "cnt"], 1),
        ("badLevel", ["attacker", "unit_upgrades", 0, "cnt"], 99),
        ("unknownObject", ["level", "buildings", 1, "data"], 0),
        ("duplicateId", ["level", "buildings", 1, "id"], 500000000),
        ("badSteps", ["sampleSteps"], [1, 0]),
    ]:
        doc = example()
        obj = doc
        for key in path[:-1]:
            obj = obj[key]
        obj[path[-1]] = value
        yield name, doc
    doc = example()
    hall = doc["level"]["buildings"][0]
    doc["cmd"][1]["c"].update(x=hall["x"] * 512, y=hall["y"] * 512)
    yield "blockedAfterFirstSpawn", doc


def verify(serial, international=False):
    out = cn.INTL_OUT if international else cn.OUT
    example = partial(cn.example, international=international)
    run = partial(cn.run, international=international)
    run_android = partial(cn.run_android, international=international)
    report = {
        "identity": example()["identity"],
        "native": False,
        "nativeCN": False,
        "gameInstalled": False,
        "nativeReferenceMatched": False,
        "model": "CoC-AI",
        "stepMs": 100,
        "sha256": {
            path: arm.sha(out / path)
            for path in [
                "intl-model" if international else "cn-model",
                arm.PROVIDER,
                "tables.json",
                "arm64-v8a/replay-worker",
            ]
        },
        "cases": {},
        "rejected": [],
        "androidRuns": 0,
    }
    with cn.android(serial, international=international) as (pool, command):
        before = pool.memory()[0]
        rejected = subprocess.run(
            [*command, "libg.so", "assets"],
            capture_output=True,
            timeout=10,
            check=False,
        )
        arm.require(
            rejected.returncode != 0 and json.loads(rejected.stdout)["status"] == 409,
            "control accepted as native",
        )
        report["nativeInitializationRejected"] = 409
        for name, doc in cases(international):
            baseline = run(doc)
            empty = deepcopy(doc)
            empty["cmd"] = []
            zero = run(empty)
            arm.require(
                not zero["hpChanges"]
                and not zero["destruction"]
                and not zero["stars"]
                and not zero["receipts"],
                "empty case damaged base",
            )
            for data, expected in [
                (doc, baseline),
                (doc, baseline),
                (empty, zero),
                (doc, baseline),
            ]:
                result = run_android(pool, data)
                arm.require(
                    result == expected,
                    f"{name}: different traces: {[k for k in result if result[k] != expected.get(k)]}",
                )
                report["androidRuns"] += 1
            report["cases"][name] = {
                **arm.check_score(baseline),
                "commands": len(baseline["receipts"]),
                "hpChanges": len(baseline["hpChanges"]),
                "samples": len(baseline["samples"]),
                "documentSha256": digest(doc),
                "traceSha256": digest(baseline),
            }
            if name == "dragon12":
                for file, record in [("example", doc), ("trace", result)]:
                    (out / f"{file}.json").write_text(
                        json.dumps(record, indent=2) + "\n"
                    )
        for name, doc in invalid(international):
            try:
                run_android(pool, doc)
            except arm.SimulationError as e:
                arm.require("status 422" in str(e), str(e))
                report["rejected"].append(name)
            else:
                raise ValueError(f"accepted invalid document: {name}")
        arm.require(
            run_android(pool, example()) == run(example()),
            "state leaked after rejection",
        )
        report["androidRuns"] += 1
        after = pool.memory()[0]
        arm.require(before["pid"] == after["pid"], "restarted worker")
        report["singleWorker"] = True
        report["allTracesMatch"] = True
        report["afterInvalidRequestMatched"] = True
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--intl", action="store_true")
    args = parser.parse_args()
    report = verify(args.serial, args.intl)
    dest = (cn.INTL_OUT if args.intl else cn.OUT) / "verification.json"
    dest.write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"{len(report['cases'])} cases, {report['androidRuns']} Android model runs, {len(report['rejected'])} rejected requests; {dest}"
    )
