"""Integration checks for a running local CN viewer. Requires the optional mac-check harness."""

import argparse
import csv
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def check(value, message):
    if not value:
        raise AssertionError(message)


def project(layout, scene):
    items = [
        dict(key=o["name"], x=o["x"] - 3, y=o["y"] - 3, level=o["level"] or 1)
        for o in scene["objects"]
    ]
    return dict(
        format="clash-playground-village",
        version=1,
        kind="home",
        name=layout["id"],
        boards=[dict(id="home", items=items)],
    )


def verify(port, output):
    def call(path, data=None, expected=200):
        raw = None if data is None else json.dumps(data).encode()
        req = Request(
            f"http://127.0.0.1:{port}" + path, raw, {"Content-Type": "application/json"}
        )
        try:
            response = urlopen(req, timeout=20)
        except HTTPError as exc:
            if exc.code != expected:
                raise ValueError(exc.read().decode()) from exc
            response = exc
        with response:
            check(response.code == expected, f"{path}: expected HTTP {expected}")
            return json.load(response)

    status = call("/health")
    cn = status["cn"]
    check(
        cn["version"] == "19.100.1"
        and cn["matched_types"] == 57
        and cn["native"] is False,
        status,
    )
    print("Editor:", status.get("editor", "preview"), "Profile:", cn["profile_sha256"])
    home = call("/api/village-catalogue")["modes"]["home"]
    check(
        len(home) == 58 and home["Town Hall"]["hp"][17] == 10800, "Incorrect CN palette"
    )
    layouts = call("/api/layouts")
    check(len(layouts) == 15, "Unexpected layouts")
    samples = []
    for layout in layouts:
        scene = call("/api/scene", {"layout": layout["id"]})
        doc = project(layout, scene)
        back = call("/api/scene", {"document": doc})
        check(back["generation"]["target_town_hall_level"] == layout["th"], layout)
        check(len(scene["objects"]) == len(back["objects"]), layout)
        for source, obj in zip(scene["objects"], back["objects"]):
            check(
                all(source[k] == obj[k] for k in ["name", "x", "y", "width", "height"]),
                source,
            )
            if obj["name"] in (
                "EmptyHeroFlag",
                "Barbarian King Altar",
                "Archer Queen Altar",
            ):
                check(obj["hitpoints"] is None, obj)
                continue
            if source["level"] is not None:
                check(source["level"] == obj["level"], source)
            if obj["kind"] != "trap":
                check(
                    obj["hitpoints"] == home[obj["name"]]["hp"][obj["level"] - 1], obj
                )
                if source["level"] is not None:
                    check(source["hitpoints"] == obj["hitpoints"], source)
        if layout["th"] == 18:
            samples.append((layout, doc))
    check(len(samples) == 2, "Expected two TH18 layouts")
    print("15 scene round trips OK")
    cat = call("/catalog")
    plan = cat["plans"][0]
    temp = call("/sample")
    items = temp["boards"][0]["items"]
    payload = dict(
        project=temp, army=0, A=plan["west"], B=plan["east"], reps=2, profile="cn-hp"
    )
    wall = next(item for item in items if item["key"] == "Wall")
    wall["level"] = 20
    call("/compare", payload, 400)
    wall["level"] = 18
    check(
        call("/compare", payload)["A"]["hp_applied"]["walls_changed"] == 1,
        "Wall edit ignored",
    )
    items.append(dict(wall))
    call("/api/scene", {"document": temp}, 400)
    call("/compare", payload, 400)
    if status.get("editor") == "village_editor.home_village":
        for endpoint in ["/api/live", "/api/replay"]:
            call(endpoint, {}, 503)
    rows = []
    for layout, doc in samples:
        for army, plan in enumerate(cat["plans"]):
            for a, b in [("west", "east"), ("north", "south")]:
                data = dict(project=doc, army=army, A=plan[a], B=plan[b], reps=3)
                base, custom = [
                    call("/compare", dict(data, profile=p)) for p in ["base", "cn-hp"]
                ]
                check(
                    base["layout_sha256"] == custom["layout_sha256"]
                    and custom["cn"] == cn,
                    "Profile mismatch",
                )
                for key, side in zip("AB", (a, b)):
                    old, new = base[key], custom[key]
                    hp = new["hp_applied"]
                    check(
                        not old.get("hp_applied")
                        and hp["building_count"] == 94
                        and hp["wall_count"] == 325,
                        hp,
                    )
                    for r in old, new:
                        check(
                            r["stable"]
                            and len(r["hashes"]) == 3
                            and len(set(r["hashes"])) == 1,
                            "Reproduction failed",
                        )
                        check(
                            not r["rejected"]
                            and r["trace"][-1][1:3] == [r["pct"], r["stars"]],
                            (layout["name"], army, side, r["rejected"]),
                        )
                    rows.append(
                        [
                            layout["name"],
                            cat["names"][army],
                            side,
                            old["pct"],
                            new["pct"],
                            old["stars"],
                            new["stars"],
                            old["ticks"],
                            new["ticks"],
                            hp["buildings_changed"],
                            hp["walls_changed"],
                            3,
                            old["hashes"][0],
                            new["hashes"][0],
                            custom["layout_sha256"],
                            custom["hp_sha256"],
                            cn["profile_sha256"],
                            custom["engine_sha256"],
                        ]
                    )
    check(len(rows) == 24, "Unexpected run count")
    print(
        f"{len(rows) * 6} runs: all stable, destruction changed {sum(r[3] != r[4] for r in rows)}, stars changed {sum(r[5] != r[6] for r in rows)}, ticks changed {sum(r[7] != r[8] for r in rows)}"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            "阵型 配兵 方向 基线摧毁率% 国服血量摧毁率% 基线星数 国服血量星数 基线时长tick 国服血量时长tick 血量变化建筑数 血量变化墙数 每侧一致重复数 基线输出SHA256 国服血量输出SHA256 几何SHA256 血量SHA256 配置SHA256 引擎SHA256".split()
        )
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8792)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent / "builds/cn/国服对照.csv",
    )
    args = parser.parse_args()
    verify(args.port, args.output)
