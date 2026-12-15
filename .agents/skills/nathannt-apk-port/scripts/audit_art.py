"""Cross-check candidate art against its CSVs and the viewer's actual selectors."""

import csv
import json
import math
import os
import subprocess
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops
from port import check, load


def rows(root, table):
    with (root / "inputs/assets/logic" / f"{table}.csv").open(
        encoding="utf-8-sig", newline=""
    ) as f:
        data = csv.DictReader(f)
        next(data)
        yield from data


def png(path, size=None):
    with Image.open(path) as im:
        check(not size or im.size == size, f"Atlas dimensions: {path}")
        check(im.getbbox(), f"Empty image: {path}")


def crew(root, extra):
    counts = Counter()
    sprites = root / "art/rendered-sprites"
    for r in rows(root, "buildings"):
        if r["Name"]:
            base = r
            level = 0
        level += 1
        role = r["DefenderCharacter"] or base["DefenderCharacter"]
        if not role or int(base["VillageType"] or 0):
            continue
        label = f"{base['Name']}/{level}"
        c = extra["settings"][label]["crew"]
        check(
            c["actor"] == "crew/" + role
            and c["count"]
            == len(c["positions"])
            == int(r["DefenderCount"] or base["DefenderCount"])
            and c["z"] == int(r["DefenderZ"] or base["DefenderZ"]),
            label + " crew mismatch",
        )
        for action in ("idle", "attack"):
            poses = extra["actors"][c["actor"]][action]
            check(
                len(poses) == 3 and all("ground" in extra["sheets"][x] for x in poses),
                label + " crew poses",
            )
        name = r["ExportName"] + ".png"
        check(Path(name).name == name, "Invalid tower filename")
        with (
            Image.open(sprites / "layered" / name) as full,
            Image.open(sprites / "tower-bodies" / name) as body,
        ):
            check(
                full.size == body.size
                and ImageChops.difference(full, body).getbbox(alpha_only=False),
                label + " crew missing",
            )
        counts[base["Name"]] += 1
    check(
        counts
        and sum(counts.values())
        == sum("crew" in v for v in extra["settings"].values()),
        "Unexpected crew count",
    )
    return dict(counts)


def audit(repo, root, info):
    art = root / "art"
    report = load(art / "report.json")
    src = info["source"]
    check(
        report["build"] == int(src["apk_version_code"])
        and report["apk_sha256"] == src["apk_sha256"],
        "Art provenance mismatch",
    )
    check(not report["errors"], "Importer errors: " + str(report["errors"])[:600])
    static = set(report["static"])
    check(
        static
        and static
        == {
            p.relative_to(art / "rendered-sprites").as_posix()
            for p in (art / "rendered-sprites").rglob("*.png")
        },
        "Sprite inventory mismatch",
    )
    for name in static:
        png(art / "rendered-sprites" / name)
    for name in ["home", "home-ground", "home-detail"]:
        png(art / "reference-sprites/landscapes" / (name + ".webp"))
    walls = load(art / "reference-sprites/walls/manifest.json")["levels"]
    for level, styles in walls.items():
        check(
            "0" in styles["standard"]
            and all(
                "buildings/" + r["file"] in static
                for variants in styles.values()
                for r in variants.values()
            ),
            "Wall " + level,
        )
    clips = art / "battle-clips"
    main = load(clips / "index.json")
    extra = load(clips / "scenery-extra.json")
    all_sheets = {}
    for pack in (main, extra):
        sheets = pack["sheets"]
        check(
            pack["buildings"]
            and pack["actors"]
            and set(pack["buildings"].values()) <= sheets.keys(),
            "Building clips missing",
        )
        for actor, actions in pack["actors"].items():
            check(
                actions
                and all(ids and set(ids) <= sheets.keys() for ids in actions.values()),
                "Broken actor: " + actor,
            )
        for k, m in sheets.items():
            check(k not in all_sheets or all_sheets[k] == m, "Conflicting sheet: " + k)
            all_sheets[k] = m
    for k, m in all_sheets.items():
        check(
            Path(k).name == k and min(m["frames"], m["columns"], m["fps"]) > 0,
            "Invalid sheet: " + k,
        )
        png(
            clips / (k + ".png"),
            (m["w"] * m["columns"], m["h"] * math.ceil(m["frames"] / m["columns"])),
        )
    shots = load(art / "shots.json")
    expected = {
        str(6000000 + i): r
        for i, r in enumerate(r for r in rows(root, "projectiles") if r["Name"])
        if r["SWF"] and r["ExportName"]
    }
    for sid, (source, names, rotate) in shots.items():
        row = expected[sid]
        count = int(row["DirectionCount"] or 0) // 2
        key = row["ExportName"]
        wanted = [f"{key}_{i + 1}" for i in range(count)] if count else [key]
        check(
            Path(row["SWF"]).stem == source
            and wanted == names
            and rotate == (row["UseRotate"] == "TRUE")
            and all(f"{source}/{n}.png" in static for n in names),
            "Projectile " + sid,
        )
    missing = {
        i: expected[i]["ExportName"] for i in sorted(expected.keys() - shots.keys())
    }
    viewer = json.loads(
        subprocess.check_output(
            [
                os.environ.get("VIEWER_PYTHON")
                or repo / ".tools/mac-python/bin/python",
                "-B",
                Path(__file__).with_name("viewer_check.py"),
                repo,
                root.resolve(),
            ],
            text=True,
        )
    )
    check(viewer["placements"], "No Home placements")
    for row in viewer["placements"]:
        check(
            row[4] in static and row[5] == "export" and row[2] == row[6],
            "Unresolved placement: " + str(row),
        )
    plans = viewer["plans"]
    check(plans, "No seasonal defenses")
    for name, plan in plans.items():
        check(
            len(plan["sprites"]) == 1 + len(plan["thresholds"])
            and set(plan["sprites"]) <= static,
            "Missing crafted stage: " + name,
        )
    from game_version import ACTIVE_SEASONAL_DEFENSE, INTL_190032019
    season = ACTIVE_SEASONAL_DEFENSE[INTL_190032019["apk_version"]] if src["apk_sha256"] == INTL_190032019["apk_sha256"] else \
        [r["Name"] for r in rows(root, "seasonal_defense") if r["Name"]][-1]
    stats = {
        "static": len(static),
        "placementRows": len(viewer["placements"]),
        "outsideViewerStyles": viewer["unmapped"],
        "walls": len(walls),
        "shots": len(shots),
        "missingShots": missing,
        "sheets": len(main["sheets"]),
        "frames": sum(s["frames"] for s in main["sheets"].values()),
        "levelEntries": len(main["actors"]),
        "unitIDs": len({k.split("/")[0] for k in main["actors"]}),
        "buildingStates": dict(Counter(x.split("/")[-1] for x in main["buildings"])),
        "idle": len(extra["buildings"]),
        "idleFrames": sum(
            extra["sheets"][x]["frames"] for x in extra["buildings"].values()
        ),
        "mergedSheets": len(all_sheets),
        "towerCrews": crew(root, extra),
        "season": season,
        "crafted": plans,
    }
    if src["apk_sha256"] == INTL_190032019["apk_sha256"]:
        for key, value in {
            "static": 1763,
            "placementRows": 591,
            "walls": 20,
            "shots": 547,
            "sheets": 4177,
            "frames": 100365,
            "levelEntries": 910,
            "unitIDs": 185,
            "idle": 181,
            "idleFrames": 9127,
            "mergedSheets": 4358,
            "season": "Season4",
        }.items():
            check(stats[key] == value, f"19.32.18 regression: {key} = {stats[key]}")
        check(
            sum(stats["towerCrews"].values()) == 58
            and len(plans) == 3
            and set(plans) == {"Inferno Candle", "Headhunter Tower", "Cake Thrower"}
            and all(v["thresholds"] == [9, 18, 27] for v in plans.values()),
            "19.32.18 layered art regression",
        )
    return stats
