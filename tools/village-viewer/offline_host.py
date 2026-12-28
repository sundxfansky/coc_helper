"""Loopback-only macOS host for the bundled viewer, Home editor and optional TH18 checks."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import threading
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "macos"
sys.path.insert(0, str(ROOT))
from preview import (
    LAYOUTS,
    TYPES,
    Preview,
    PreviewServer,
    index_page,
    preview_style,
    sample_scene,
)

try:
    from macos import lab
except (ImportError, OSError, subprocess.SubprocessError):
    lab = None

LOCK = threading.Lock()
STYLES = {s["name"]: s for s in TYPES.values()}
HALL = "Town Hall"
RETIRED = {"Barbarian King Altar", "Archer Queen Altar"}
CN = None


def international():
    return CN is not None and CN["source"]["apk_version_code"] == "190032019"


def profile_fields():
    return {"intl" if international() else "cn": cn_info()}


def cn_info():
    if CN is None:
        return None
    return dict(
        version=CN["source"]["apk_version"],
        profile_sha256=CN["digest"],
        apk_sha256=CN["source"]["apk_sha256"],
        matched_types=len(CN["entries"]),
        scope="building_wall_hp_only",
        native=False,
    )


def cn_sample(o, th):
    if not CN:
        return dict(o, level=th) if o["name"] == HALL else o
    entry = CN["entries"].get(o["name"])
    if not entry:
        return o
    if o["name"] in RETIRED:
        return dict(o, level=None, hitpoints=None)
    if o["name"] == HALL:
        level = th
    elif th == 18:
        level = max(
            (i for i, v in enumerate(entry["minimum"], 1) if v is not None and v <= th),
            default=None,
        )
    else:
        level = None
    return dict(o, level=level, hitpoints=entry["hp"][level - 1] if level else None)


def cn_hp(doc):
    if not CN:
        raise ValueError("未载入发行版数值表")
    data = {"buildings": [], "walls": []}
    for item in doc["boards"][0]["items"]:
        name, level = item["key"], item["level"]
        if name == "EmptyHeroFlag":
            continue
        if name in RETIRED:
            raise ValueError("旧英雄祭坛仅供历史阵型预览")
        entry = CN["entries"][name]
        minimum = entry["minimum"][level - 1]
        if minimum is None or minimum > 18:
            raise ValueError(f"{name} 等级 {level} 不符合当前版本 18 本的表内等级要求")
        if entry["kind"] == "trap":
            continue
        data["walls" if name == "Wall" else "buildings"].append(entry["hp"][level - 1])
    return data


SAMPLES = [k for k, info in LAYOUTS.metadata() if info["th"] == 18]


def palette():
    result = {}
    for key, style in STYLES.items():
        entry = preview_style(style)
        if key == HALL:
            entry["group"] = "hall"
        elif style["buildingClass"] == "Army":
            entry["group"] = "army"
        # One-based editor levels, with optional local CN HP tables.
        levels = 19 if key == HALL else 1
        health = (
            CN["entries"][key]["hp"] if CN and key in CN["entries"] else [None] * levels
        )
        result[key] = dict(entry, hp=health, images=[None] * len(health))
    return {"modes": {"home": result}}


def sample(key):
    if not isinstance(key, str) or LAYOUTS.path_for(key) is None:
        raise ValueError("未知阵型")
    s = sample_scene(key)
    th = s["generation"]["target_town_hall_level"]
    return dict(s, objects=[cn_sample(o, th) for o in s["objects"]])


def project(key, objects=None):
    items = [
        dict(key=o["name"], x=o["x"] - 3, y=o["y"] - 3, level=o["level"] or 1)
        for o in (sample(key)["objects"] if objects is None else objects)
    ]
    return dict(
        format="clash-playground-village",
        version=1,
        kind="home",
        name=key,
        boards=[dict(id="home", items=items)],
    )


def edited(doc):
    if (
        not isinstance(doc, dict)
        or doc.get("format") != "clash-playground-village"
        or doc.get("version") != 1
        or doc.get("kind") != "home"
    ):
        raise ValueError("仅支持主村庄编辑文件")
    name, boards = doc.get("name"), doc.get("boards")
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 64
        or not isinstance(boards, list)
        or len(boards) != 1
        or not isinstance(boards[0], dict)
        or boards[0].get("id") != "home"
    ):
        raise ValueError("无效的村庄名称或地图")
    items = boards[0].get("items")
    if not isinstance(items, list) or len(items) > 44**2:
        raise ValueError("布局规模超限")
    occupied, objects, halls = set(), [], []
    for i, item in enumerate(items):
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("key"), str)
            or item["key"] not in STYLES
        ):
            raise ValueError("未知建筑")
        key = item["key"]
        s = STYLES[key]
        x, y, level = (item.get(k) for k in ("x", "y", "level"))
        cn_entry = CN["entries"].get(key) if CN else None
        limit = len(cn_entry["hp"]) if cn_entry else (19 if key == HALL else 1)
        if not all(type(n) is int for n in (x, y, level)) or not 1 <= level <= limit:
            raise ValueError("无效的坐标或等级")
        if key == HALL:
            halls.append(level)
        if x < 0 or y < 0 or x + s["width"] > 44 or y + s["height"] > 44:
            raise ValueError(f"{key} 超出地图")
        tiles = {
            (x + dx, y + dy) for dx in range(s["width"]) for dy in range(s["height"])
        }
        if occupied & tiles:
            raise ValueError(f"{key} 与其他建筑重叠")
        occupied.update(tiles)
        objects.append(
            dict(
                s,
                id=i,
                x=x + 3,
                y=y + 3,
                level=level if key == HALL or cn_entry else None,
                orientation=None,
                hitpoints=cn_entry["hp"][level - 1]
                if cn_entry and key not in RETIRED
                else None,
                sprite=None,
            )
        )
    if len(halls) != 1:
        raise ValueError("需要且只允许一个大本营")
    digest = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()
    return dict(
        board=dict(left=0, top=0, right=50, bottom=50),
        playArea=dict(left=3, top=3, right=47, bottom=47),
        defenseKey=digest,
        layoutRevision=digest,
        objects=objects,
        wallStyles={},
        generation={"target_town_hall_level": halls[0]},
        defense=dict(layout={}, generated={}, initial={}),
    )


def sample_angles():
    # Keep known headings on the same type and tile, even after an unrelated edit.
    angles = {}
    for key in SAMPLES:
        data = json.loads(LAYOUTS.path_for(key).read_bytes())["village"]["layout"][
            "objects"
        ]
        for o in data:
            if "aim_angle" in o["state"]:
                angles[(o["data"]["name"], o["x"], o["y"])] = o["state"]["aim_angle"]
    return angles


ANGLES = sample_angles()


def geometry(doc):
    scene = edited(doc)
    if scene["generation"]["target_town_hall_level"] != 18:
        raise ValueError("近似验证只支持 18 本")
    layout = dict(
        name=doc["name"],
        walls=[],
        buildings=[],
        traps=[],
        defending_heroes=[],
        defending_cc_troops=[],
    )
    for o in scene["objects"]:
        x, y = o["x"], o["y"]
        name = o["name"].replace(" ", "").replace("-", "")
        if name == "EmptyHeroFlag":
            continue
        if name == "Wall":
            layout["walls"].append([x, y])
            continue
        if o["kind"] == "trap":
            layout["traps"].append(
                dict(
                    instance_id=len(layout["traps"]) + 1,
                    trap_id=name,
                    tile_x=x,
                    tile_y=y,
                    mode="Default",
                )
            )
            continue
        name = {"SiegeWorkshop": "Workshop", "BOBsHut": "BobsHut"}.get(name, name)
        layout["buildings"].append(
            dict(
                instance_id=len(layout["buildings"]) + 1,
                building_id=name,
                tile_x=x,
                tile_y=y,
                mode=lab.CAT["modes"].get(name, "Default"),
                direction_deg=ANGLES.get((o["name"], x, y), 0),
            )
        )
    return layout


class Host(Preview):
    editor = "preview"
    model_troops = None

    def catalogue(self):
        return palette()

    def scene(self, data):
        doc = data.get("document")
        return edited(doc) if doc is not None else sample(data.get("layout"))

    def local(self):
        hosts = [
            f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")
        ]
        return self.headers.get("Host") in hosts and self.headers.get("Origin") in [
            None
        ] + ["http://" + h for h in hosts]

    def do_GET(self):
        if not self.local():
            return self.json({}, 403)
        path = urlsplit(self.path).path
        versions = getattr(self.server, "versions", None)
        if path == "/health":
            return self.json(
                dict(
                    app="PlaygroundMac/1",
                    editor=self.editor,
                    **(versions or {}),
                    **profile_fields(),
                    layouts=len(LAYOUTS.index),
                    engine=lab.CAT["engine"] if lab else None,
                )
            )
        if path in ("/", "/village-editor"):
            editor = path != "/"
            page = index_page(
                self.lang, "village-editor.html" if editor else "index.html",
                preview=not editor, versions=versions,
            )
            page = page.replace(
                b"<html ",
                b"<html data-mac "
                + (b"data-intl data-layout-links " if international() else b"data-cn " if CN else b"")
                + (b"data-check " if lab else b""),
                1,
            )
            return self.reply(page, "text/html; charset=utf-8")
        if path == "/api/village-catalogue":
            return self.json(self.catalogue())
        if lab:
            if path == "/sample":
                return self.json(project(SAMPLES[0]))
            if path == "/catalog":
                return self.json(
                    dict(
                        lab.CAT,
                        **profile_fields(),
                        modelTroops=self.model_troops,
                        trapKeys=[k for k, s in STYLES.items() if s["kind"] == "trap"],
                    )
                )
            if path == "/lab":
                return self.reply(
                    (HERE / "lab.html").read_bytes(), "text/html; charset=utf-8"
                )
        super().do_GET()

    def do_POST(self):
        if not self.local() or self.headers.get_content_type() != "application/json":
            return self.json({}, 403)
        path = urlsplit(self.path).path
        if international() and path == "/api/layout-link":
            from layout_links import respond
            return respond(self)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if international() and path == "/api/scene":
                from layout_links import MAX_BYTES
                if not 0 < size <= MAX_BYTES + 4096:
                    from localization import tr
                    return self.json({"error": tr(self.lang, "layout_snapshot_limit")}, 400)
            elif not 0 < size <= 240000:
                raise ValueError("请求体为空或超过 240 KB")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("需要 JSON 对象")
            if path == "/api/scene":
                return self.json(self.scene(data))
            if CN and path.startswith(("/api/replay", "/api/live", "/api/battle")):
                return self.json({"error": "离线数据模式不提供原生战斗"}, 503)
            if path == "/model/trace" and self.model_troops:
                with LOCK:
                    result = self.model_trace(data)
                return self.json(result)
            if path == "/compare" and lab:
                layout = geometry(data.get("project"))
                hp_key = "intl-hp" if international() else "cn-hp"
                profile = data.get("profile", hp_key if CN else "base")
                if profile not in (hp_key, "base"):
                    raise ValueError("未知属性来源")
                hp = cn_hp(data["project"]) if profile == hp_key else None
                data["profile"] = profile
                with LOCK:
                    out = lab.compare(data, layout, hp)
                if hp:
                    out.update(profile_fields())
                    out["hp_sha256"] = hashlib.sha256(
                        json.dumps(hp, sort_keys=True).encode()
                    ).hexdigest()
                return self.json(out)
            self.json({}, 404)
        except (ValueError, csv.Error, RecursionError) as e:
            self.json({"error": str(e)}, 400)
        except subprocess.TimeoutExpired:
            self.json({"error": "计算超时"}, 504)


def main():
    global CN
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--port", type=int, default=8790)
    args.add_argument("--cn-profile", type=Path)
    options = args.parse_args()
    if options.cn_profile:
        from cn_profile import read_profile

        CN = read_profile(options.cn_profile)
    with PreviewServer(("127.0.0.1", options.port), Host) as http:
        print(f"Playground Mac · http://127.0.0.1:{http.server_port}/", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
