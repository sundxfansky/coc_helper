"""Verify the 19.32.21 Docker bridge or run a trusted local Home Village replay."""

import argparse
import json
import subprocess
from copy import deepcopy
from pathlib import Path

from clash_sim import MAX_TICKS, ReplayPool, SimulationError
from intl_runtime import NATIVE, NDK, ROOT, digest, prepare_worker

REFERENCE = ROOT / "examples/reference-19.32.4/attack.json"
SCORE = ("stars", "destruction", "finalTick")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def layout_case(template, path):
    """Synthetic attack using only the coordinates and IDs of a repository layout."""
    village = json.loads(path.read_bytes())["village"]
    th = village["town_hall_level"]
    doc = deepcopy(template)
    level = doc["level"]
    level.update(buildings=[], traps=[], heroFlags=[])
    for index, item in enumerate(village["layout"]["objects"]):
        source = item["data"]["global_id"]
        table = item["data"]["table"]
        if table not in ("buildings", "traps") or source in (
            1000022,
            1000025,
            1000030,
            1000066,
        ):
            continue
        row = {
            "id": (500000000 if table == "buildings" else 503000000) + index,
            "data": source,
            "x": item["x"],
            "y": item["y"],
            "lvl": th - 1 if source == 1000001 else 0,
        }
        if source == 1000071:
            row["numHeroes"] = 0
        level[table].append(row)
    doc["attacker"].update(
        town_hall_lvl=th - 1,
        units=[{"id": 4000008, "cnt": 8}],
        unit_upgrades=[{"id": 4000008, "cnt": 0}],
    )
    doc["defender"]["town_hall_lvl"] = th - 1
    doc["end_tick"] = MAX_TICKS
    doc["cmd"] = [
        {
            "ct": 7962,
            "c": {
                "base": {"t": (second * 1000 + 15) // 16},
                "d": 4000008,
                "x": 13056,
                "y": 768,
                "a": False,
                "s": 0,
            },
        }
        for second in range(1, 9)
    ]
    return doc


def checked(result, doc):
    require(
        result["status"] == 0
        and result["finalTick"] == doc["end_tick"]
        and result["commandCount"] == len(doc["cmd"])
        and result["pendingCommands"] == 0,
        "Worker did not complete the requested commands and ticks",
    )
    require(
        0 <= result["stars"] <= 3 and 0 <= result["destruction"] <= 100,
        "Score outside range",
    )
    return {
        key: result[key]
        for key in (*SCORE, "commandCount", "contextFinished", "scoreFinalized")
    }


def load_case(path):
    raw = json.loads(path.read_bytes())
    require(isinstance(raw, dict), "Expected a native replay document")
    expected = None
    if "format" in raw:
        require(
            raw["format"] == "clash-playground-replay"
            and raw.get("version") == 1
            and raw.get("build") == "19.32.21",
            "Expected a 19.32.21 recording",
        )
        expected = raw.get("result")
        if expected is not None:
            require(
                isinstance(expected, dict)
                and all(type(expected.get(k)) is int for k in SCORE),
                "Invalid expected result",
            )
        raw = raw.get("document")
    require(
        isinstance(raw, dict)
        and all(
            isinstance(raw.get(k), dict)
            for k in ("attacker", "defender", "level", "calendar", "globals")
        )
        and isinstance(raw.get("cmd"), list)
        and type(raw.get("end_tick")) is int
        and 0 <= raw["end_tick"] <= MAX_TICKS,
        "Incomplete native replay document",
    )
    require(
        "capital_district" not in raw["level"] and "direct2" not in raw["level"],
        "This runner verifies ordinary Home Village attacks only",
    )
    return raw, expected


def repeats(command, doc, expected=None):
    results = []
    for _ in range(3):
        with ReplayPool(1, worker_command=command) as pool:
            results.append(checked(pool.run(doc), doc))
    require(
        results[0] == results[1] == results[2], f"Cold-start results differ {results}"
    )
    if expected is not None:
        require(
            all(results[0][k] == expected[k] for k in SCORE),
            f"Expected {expected}, measured {results[0]}",
        )
    return results


def check_live(pool, doc, expected):
    empty = {**doc, "cmd": []}
    control = checked(pool.run(empty), empty)
    require(
        control["stars"] == control["destruction"] == 0, "Empty control caused damage"
    )
    with pool.session(empty) as session:
        tick = doc["cmd"][0]["c"]["base"]["t"]
        session.live_step(tick)
        sample = session.live_step(200, doc["cmd"], recalls=True, actor_visuals=True)
        require(
            sample["commandApplied"] == [True]
            and sample["actorFrame"][1]
            and sample["actorVisualFrame"][1],
            "No live deployment",
        )
        require(not sample["scoreFinalized"] and sample["destruction"] == 0,
                "The single-building control was scored before the first hit")
        finish = session.live_step(doc["end_tick"])
        require(checked(finish, doc) == expected, "Live and recorded results differ")
        reset = session.reset()
        require(
            reset["finalTick"] == 0 and reset["frame"] == session.initial["frame"],
            "Reset did not restore buildings",
        )
    return {
        "emptyControl": control,
        "actorAt200": sample["actorFrame"][1][0],
        "visualAt200": sample["actorVisualFrame"][1][0],
        "liveMatchesReplay": True,
        "resetRestored": True,
    }


def check_visual(pool, doc, score):
    ticks = [0, 200, 500, doc["end_tick"]]
    result = pool.run(
        doc,
        ticks,
        view=3,
        actor_ticks=ticks,
        actor_visuals=True,
        actor_health=True,
        projectiles=True,
        spells=True,
        defenses=True,
    )
    require(checked(result, doc) == score, "Visual sampling changed the result")
    require(
        [frame["tick"] for frame in result["samples"]] == ticks
        and [t for t, _ in result["actorFrames"]] == ticks
        and [t for t, _ in result["actorVisualFrames"]] == ticks,
        "Missing frame",
    )
    require(
        any(row[1] == 4000008 for row in result["actorFrames"][1][1]),
        "Missing Dragon at tick 200",
    )
    require(
        sorted(result["placements"])
        == sorted([b["id"], b["data"], b["lvl"]] for b in doc["level"]["buildings"]),
        "Building identities or levels differ",
    )
    return {
        "ticks": ticks,
        "actorCounts": [len(rows) for _, rows in result["actorFrames"]],
        "projectileSamplesWithData": sum(
            bool(rows) for _, rows in result["projectileFrames"]
        ),
        "defenseSamplesWithData": sum(
            bool(rows) for _, rows in result["defenseFrames"]
        ),
    }


def mixed_attack(pool, base):
    doc = deepcopy(base)
    avatar = doc["attacker"]
    avatar["units"].append({"id": 4000000, "cnt": 2})
    avatar["unit_upgrades"].append({"id": 4000000, "cnt": 0})
    avatar.update(
        spells=[{"id": 26000002, "cnt": 1}], spell_upgrades=[{"id": 26000002, "cnt": 0}]
    )
    for tick in (75, 76):
        barbarian = deepcopy(doc["cmd"][0])
        barbarian["c"].update(base={"t": tick}, d=4000000)
        doc["cmd"].append(barbarian)
    doc["cmd"].sort(key=lambda c: c["c"]["base"]["t"])
    control = checked(pool.run(doc), doc)
    doc["cmd"].append(
        {"ct": 7495, "c": {"base": {"t": 120}, "x": 13056, "y": 2500, "d": 26000002}}
    )
    doc["cmd"].sort(key=lambda c: c["c"]["base"]["t"])
    result = pool.run(
        doc, actor_ticks=[100, 150, 200, 300], spells=True, actor_visuals=True
    )
    require(
        {row[1] for row in result["actorFrames"][0][1]} >= {4000000, 4000008},
        "Missing unit type",
    )
    active = [
        t
        for t, rows in result["spellFrames"]
        if any(row[1] == 26000002 for row in rows)
    ]
    require(active and active[0] >= 120, "Missing Rage spell")
    score = checked(result, doc)
    require(score == checked(pool.run(doc), doc), "Spell sampling changed the result")
    return {"withoutRage": control, "withRage": score, "firstRageTick": active[0]}


def suite(command, report):
    hello = subprocess.run(
        command, input="QUIT\n", text=True, capture_output=True, timeout=45, check=True
    )
    report["workerResponse"] = json.loads(hello.stdout)
    report["registry"] = hello.stderr.strip().splitlines()
    require(
        report["workerResponse"]["status"] == 0
        and "Native registry populated with 122 local tables." in report["registry"],
        "Unexpected native registry or worker status",
    )
    template = json.loads(REFERENCE.read_bytes())
    report["referenceSource"] = "19.32.4 cross-version control"
    report["coldStarts"] = repeats(command, template)
    score = report["coldStarts"][0]
    require(
        score["scoreFinalized"] and score["stars"] == 3 and score["destruction"] == 100,
        "Control attack did not finish",
    )
    report["nativeBattleExecuted"] = True
    print("三次冷启动一致", score, flush=True)
    cases = report["syntheticLayouts"] = []
    from verify_reference import verify_archer_town_hall

    with ReplayPool(1, worker_command=command) as pool:
        report.update(check_live(pool, template, score))
        verify_archer_town_hall(pool, template)
        report["archerTownHallVerified"] = True
        for path in sorted(
            (ROOT / "examples/villages").glob("th*-*.json"),
            key=lambda p: (int(p.name[2:].split("-")[0]), p.name),
        ):
            doc = layout_case(template, path)
            if not cases:
                invalid = deepcopy(doc)
                hall = next(
                    b for b in invalid["level"]["buildings"] if b["data"] == 1000071
                )
                del hall["numHeroes"]
                try:
                    pool.run(invalid)
                except SimulationError as exc:
                    require("status 6)" in str(exc), str(exc))
                    report["missingHeroRosterRejected"] = True
                else:
                    raise ValueError("Accepted an incomplete Hero Hall")
            result = checked(pool.run(doc), doc)
            require(
                result["scoreFinalized"] and result["contextFinished"],
                f"Unfinished battle {path.name}",
            )
            row = {
                "layout": path.name,
                "buildings": len(doc["level"]["buildings"]),
                "traps": len(doc["level"]["traps"]),
                **result,
            }
            if doc["defender"]["town_hall_lvl"] == 8:
                report["mixedTH9"] = mixed_attack(pool, doc)
            if doc["defender"]["town_hall_lvl"] in (6, 18):
                row["frames"] = check_visual(pool, doc, result)
            cases.append(row)
            print(
                path.stem,
                result["stars"],
                "星",
                result["destruction"],
                "%",
                result["finalTick"],
                "tick",
                flush=True,
            )
        require(
            {int(r["layout"][2:].split("-")[0]) for r in cases} == set(range(7, 20)),
            "Missing TH7–19 coverage",
        )
        require(
            checked(pool.run(template), template) == score,
            "Worker state leaked between battles",
        )
    report["sameBuildKnownResultCompared"] = False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk", type=Path, default=NDK)
    parser.add_argument(
        "--replay",
        type=Path,
        help="Trusted local raw attack.json or 19.32.21 recording",
    )
    args = parser.parse_args()
    if args.replay:
        doc, expected = load_case(args.replay)
    command, report = prepare_worker(args.ndk)
    print(
        "国际服 19.32.21 · Docker x86_64 · 构建",
        report["guest"]["bridgeBuild"],
        flush=True,
    )
    if args.replay:
        report["documentSha256"] = digest(args.replay)
        report["coldStarts"] = repeats(command, doc, expected)
        report["comparedWithSuppliedResult"] = expected is not None
        print(json.dumps(report, indent=2))
        return
    suite(command, report)
    output = NATIVE / "verification.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print("原生回放、实时下兵、重置和阵型测试通过。报告", output)


if __name__ == "__main__":
    main()
