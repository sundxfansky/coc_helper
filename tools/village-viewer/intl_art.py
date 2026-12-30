"""Local APK artwork importer. Use with the optional SC Studio reader on PYTHONPATH."""

import argparse
import csv
import hashlib
import json
import math
import struct
import tempfile
import zipfile
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import texture2ddecoder
import zstandard
from PIL import Image
from sc_studio.document import Document

from crafted_defenses import season_archetypes
from game_version import ACTIVE_SEASONAL_DEFENSE
from intl_equipment import export_equipment

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / ".tools/intl-inputs/190032022"
ART = ROOT / "extracts/derived/village-viewer/apk-190032022"
WHITE = (255, 255, 255, 255, 0, 0, 0)


def atlas(data):
    # Size-prefixed SCTX metadata followed by mip metadata and ASTC blocks.
    if data[8:12] != b"SCTX":
        raise ValueError("Invalid SCTX header")
    n, root = struct.unpack_from("<II", data)
    fmt, w, h, codec, length = struct.unpack_from("<IHHII", data, root + 8)
    block = {204: 4, 206: 5, 208: 6, 212: 8}[fmt]
    expected = math.ceil(w / block) * math.ceil(h / block) * 16
    if length != expected or not 0 < max(w, h) <= 8192:
        raise ValueError((fmt, w, h, length, expected))
    start = n + 8 + struct.unpack_from("<I", data, n + 4)[0]
    if codec == 5:
        raw = zstandard.ZstdDecompressor().decompress(
            data[start:], max_output_size=expected
        )
    elif codec == 12 and len(data) - start - expected in range(16):
        raw = data[-expected:]
    else:
        raise ValueError((fmt, codec, len(data), start, expected))
    if len(raw) != expected:
        raise ValueError("Truncated ASTC texture")
    pixels = texture2ddecoder.decode_astc(raw, w, h, block, block)
    return np.frombuffer(pixels, dtype=np.uint8).reshape(h, w, 4)


class Package:
    def __init__(self, archive, scratch):
        self.archive = archive
        self.scratch = scratch
        self.sheet = lru_cache(maxsize=2)(self.sheet)
        self.texture = lru_cache(maxsize=10)(self.texture)
        self.paths = {}
        for member in archive.namelist():
            if not member.startswith("assets/base-attachments/") or not member.endswith(
                ".scattachment"
            ):
                continue
            with archive.open(member) as f:
                version, offset, n = struct.unpack("<III", f.read(12))
                if version != 1 or not 0 < n <= offset - 12 <= 1024:
                    continue
                name = f.read(n).decode()
            if name.startswith("source_assets:/sc/"):
                self.paths[name.split("/")[-1]] = (member, offset)

    def read(self, name):
        member, offset = self.paths[name]
        return self.archive.read(member)[offset:]

    def sheet(self, key):
        path = self.scratch / "source.sc"
        path.write_bytes(self.read(key + ".sc"))
        return Movie(self, Document.load(path))

    def texture(self, name):
        return atlas(self.read(name))


class Movie:
    def __init__(self, package, doc):
        self.package = package
        self.doc = doc
        self.exports = {name: i for i, names in doc.names.items() for name in names}
        self.objects = {}
        self.embedded = {}

    def obj(self, i):
        if i not in self.objects:
            self.objects[i] = self.doc.resource(i, True)
        return self.objects[i]

    def idle_tracks(self, key, cycle):
        # Each SC child has its own clock. Some timelines are actually selectors
        # (capacity, angle, training, doors, attack), not animation cycles.
        tracks = {}

        def visit(i, name, root=False):
            if i in tracks:
                return
            obj = self.obj(i)
            frames = obj.get("frames")
            if not frames:
                return
            length = 1
            if root:
                if cycle:
                    length = next(
                        (
                            j + 1
                            for j, f in enumerate(frames)
                            if f["label"] == "deactive_end"
                        ),
                        len(frames),
                    )
            elif (
                (not name or name == "idle_electricity")
                and len(frames) < 360
                and not any(f["label"] for f in frames)
            ):
                length = len(frames)
            tracks[i] = length
            if name in {"resource", "door", "turret_load", "spell_color"}:
                return
            for idx, _, _ in frames[0]["elements"]:
                child = obj["children"][idx]
                visit(child["id"], child["name"])

        visit(self.exports[key], "", True)
        return tracks

    def layers(self, i, t, matrix, color=WHITE, depth=0, tracks=None):
        if depth > 32:
            raise ValueError("Nested timeline too deep")
        obj = self.obj(i)
        if "commands" in obj:
            for cmd in obj["commands"]:
                vertices = np.array(cmd["vertices"])
                if len(vertices) < 3:
                    continue
                xy = vertices[:, :2] @ matrix[:2, :2].T + matrix[:2, 2]
                yield cmd["texture_index"], xy, vertices[:, 2:] / 65535, color
            return
        if not obj.get("frames"):
            return
        period = len(obj["frames"]) if tracks is None else tracks.get(i, 1)
        frame = obj["frames"][t % period]
        bank = self.doc.bank(obj["matrix_bank_index"])
        for idx, mi, ci in frame["elements"]:
            child = obj["children"][idx]
            if child["name"] in ("bounds", "hit_area", "hitbox"):
                continue
            mat = matrix
            if mi != 65535:
                a, b, c, d, x, y = bank["matrices"][mi]
                mat = matrix @ np.array([[a, c, x], [b, d, y], [0, 0, 1]])
            tint = color
            if ci != 65535:
                local = bank["colors"][ci]
                tint = tuple(local[j] * color[j] / 255 for j in range(4)) + tuple(
                    color[j + 4] + local[j + 4] * color[j] / 255 for j in range(3)
                )
                if tint[3] < 1:
                    continue
            yield from self.layers(child["id"], t, mat, tint, depth + 1, tracks)

    def render(self, key, t=0, scale=1, *, tracks=None):
        layers = list(
            self.layers(
                self.exports[key], t, np.diag([scale, scale, 1.0]), tracks=tracks
            )
        )
        if not layers:
            return None
        pts = np.concatenate([l[1] for l in layers])
        origin = np.floor(pts.min(axis=0)).astype(int)
        w, h = np.ceil(pts.max(axis=0)).astype(int) - origin + 1
        if max(w, h) > 4096:
            raise ValueError((key, w, h))
        out = Image.new("RGBA", (w, h))
        for idx, xy, uv, tint in layers:
            tex = self.doc.tables["Textures"]["textures"][idx]["highres"]
            if tex["external_texture"]:
                source = self.package.texture(tex["external_texture"])
            else:
                if idx not in self.embedded:
                    self.embedded[idx] = atlas(bytes(tex["data"]))
                source = self.embedded[idx]
            src = uv * source.shape[1::-1] - 0.5
            xy = xy - origin
            offset = np.floor(xy.min(axis=0)).astype(int)
            dest = xy - offset
            size = np.ceil(dest.max(axis=0)).astype(int) + 1
            # SC vertices describe the clipped border of an affine atlas patch.
            affine = np.linalg.lstsq(
                np.column_stack((src, np.ones(len(src)))), dest, rcond=None
            )[0].T
            layer = cv2.warpAffine(source, affine, tuple(size))
            mask = np.zeros(layer.shape[:2], np.uint8)
            cv2.fillConvexPoly(
                mask,
                cv2.convexHull(np.rint(dest * 16).astype(np.int32)),
                255,
                cv2.LINE_AA,
                shift=4,
            )
            layer[:, :, 3] = cv2.multiply(layer[:, :, 3], mask, scale=1 / 255)
            if tint != WHITE:
                for channel, j in enumerate((2, 1, 0, 3)):
                    layer[:, :, channel] = cv2.convertScaleAbs(
                        layer[:, :, channel],
                        alpha=tint[j] / 255,
                        beta=tint[j + 4] if j != 3 else 0,
                    )
            out.alpha_composite(
                Image.frombytes("RGBA", tuple(size), layer.tobytes(), "raw", "BGRA"),
                tuple(offset),
            )
        crop = out.getchannel("A").getbbox()
        if not crop:
            return None
        return out.crop(crop), tuple(int(a + b) for a, b in zip(origin, crop[:2]))


def rows(name):
    with (INPUT / f"assets/logic/{name}.csv").open(
        encoding="utf-8-sig", newline=""
    ) as f:
        reader = csv.DictReader(f)
        next(reader)
        yield from reader


def animations():
    result = defaultdict(dict)
    with (INPUT / "assets/csv/animations.csv").open(
        encoding="utf-8-sig", newline=""
    ) as f:
        for row in csv.reader(f):
            if not row:
                continue
            if row[0]:
                group = result[row[0]]
            elif row[1] == "Name":
                fields = row
            elif row[1] in {
                "walk",
                "attack",
                "idle",
                "celebrate",
                "die",
                "ability",
                "attack2",
                "jump",
                "spawn",
            }:
                values = dict(zip(fields, row))
                if values.get("SWF") and values.get("ExportName"):
                    group.setdefault(row[1], values)
    return result


def save_json(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(path)


def composite(*frames):
    """Stack cropped SC frames without losing their shared stage origin."""
    left = min(x for _, (x, _) in frames)
    top = min(y for _, (_, y) in frames)
    right = max(x + im.width for im, (x, _) in frames)
    bottom = max(y + im.height for im, (_, y) in frames)
    canvas = Image.new("RGBA", (right - left, bottom - top))
    for image, (x, y) in frames:
        canvas.alpha_composite(image, (x - left, y - top))
    return canvas, (left, top)


class Importer:
    def __init__(self, package, out, *, clips="battle-clips"):
        self.package = package
        self.out = out
        self.clips = out / clips
        self.clips.mkdir(parents=True, exist_ok=True)
        self.index = {
            "version": 1,
            "actors": {},
            "settings": {},
            "buildings": {},
            "sheets": {},
        }
        self.walls = {}
        self.shots = {}
        self.errors = {}
        self.static = {}
        self.keys = {}
        self.backdrops = {}
        self.registered_boxes = {}

    def still(self, source, key, *, projectile=False):
        if not key or not source or source + ".sc" not in self.package.paths:
            return
        rel = f"{source}/{key}.png"
        if rel in self.static:
            return self.static[rel]
        movie = self.package.sheet(source)
        if key not in movie.exports:
            return
        try:
            frame = movie.render(key)
            if projectile and not frame:
                frames = movie.obj(movie.exports[key]).get("frames", [])
                for t in range(1, len(frames)):
                    frame = movie.render(key, t)
                    if frame:
                        break
        except (KeyError, ValueError, IndexError) as error:
            self.errors[rel] = str(error)
            return
        if not frame:
            return
        return self.save_still(rel, frame)

    def save_still(self, rel, frame):
        image, offset = frame
        if Path(rel).is_absolute() or ".." in Path(rel).parts or "\\" in rel:
            raise ValueError(f"Invalid sprite path: {rel!r}")
        path = self.out / "rendered-sprites" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, compress_level=2)
        self.static[rel] = offset
        return offset

    def timeline(self, source, key, *, rubble=False, poses=None, idle=None, max_edge=112):
        if (source, key) in self.keys:
            return self.keys[source, key]
        movie = self.package.sheet(source)
        if key not in movie.exports:
            return
        obj = movie.obj(movie.exports[key])
        count = len(obj.get("frames", [])) or 1
        if idle is not None:
            tracks = movie.idle_tracks(key, idle)
            original = max(tracks.values(), default=1)
            if original < 2:
                return
            # Sample at up to 12 fps, keeping the original duration for long loops.
            count = min(72, math.ceil(original * 12 / (obj.get("framerate") or 24)))
            poses = [i * original // count for i in range(count)]
        else:
            tracks = None
        count = len(poses) if poses else count
        if count > 512:
            return
        background = self.backdrops.get(key) if tracks is not None else None
        images = []
        for t in poses or range(count):
            frame = movie.render(key, t, tracks=tracks)
            if frame:
                images.append(composite(background, frame) if background else frame)
            else:
                images.append((Image.new("RGBA", (1, 1)), (0, 0)))
        if tracks is not None:
            first, anchor = images[0]
            pixels = first.tobytes()
            if not first.getbbox() or all(
                pos == anchor and im.tobytes() == pixels for im, pos in images
            ):
                return
        x = min(pos[0] for im, pos in images)
        y = min(pos[1] for im, pos in images)
        right = max(pos[0] + im.width for im, pos in images)
        bottom = max(pos[1] + im.height for im, pos in images)
        scale = min(
            1,
            (240 if rubble else 160 if tracks is not None else max_edge)
            / max(right - x, bottom - y),
        )
        w, h = math.ceil((right - x) * scale), math.ceil((bottom - y) * scale)
        cols = math.ceil(math.sqrt(count * h / w))
        cols = min(cols, count)
        atlas = Image.new("RGBA", (cols * w, math.ceil(count / cols) * h))
        for i, (im, (a, b)) in enumerate(images):
            cell = Image.new("RGBA", (right - x, bottom - y))
            cell.paste(im, (a - x, b - y))
            if scale < 1:
                cell = cell.resize((w, h), Image.Resampling.LANCZOS)
            atlas.paste(cell, (i % cols * w, i // cols * h))
        if not atlas.getbbox():
            return
        signature = (
            w,
            h,
            cols,
            count,
            obj.get("framerate"),
            x,
            y,
            bool(rubble),
            bool(poses),
        )
        digest = hashlib.blake2s(
            repr(signature).encode() + atlas.tobytes(), digest_size=10
        ).hexdigest()
        meta = {
            "w": w,
            "h": h,
            "columns": cols,
            "original": count,
            "frames": count,
            "fps": obj.get("framerate") or 24,
            "bounds": [0, 0, w, h],
            "source": source + "/" + key,
        }
        if tracks is not None:
            meta["original"] = original
            # The static placement box corresponds to the first frame, not the
            # union of animated frames (e.g. smoke above the builder's hut).
            # Match readSprite's alpha cutoff, including faint outer glows.
            l, t, r, b = (
                first.getchannel("A").point(lambda a: 255 if a >= 35 else 0).getbbox()
            )
            if key in self.registered_boxes:
                anchor, (r, b) = self.registered_boxes[key]
                l = t = 0
            meta["rest"] = [
                (l + anchor[0] - x) * w / (right - x),
                (t + anchor[1] - y) * h / (bottom - y),
                (r - l) * w / (right - x),
                (b - t) * h / (bottom - y),
            ]
        if not rubble and not poses and x <= 0 <= right and y <= 0 <= bottom:
            meta["ground"] = [-x * scale, -y * scale]
            # Preserve the coordinate scale across differently sized poses.
            meta["sourceSpan"] = max(right - x, bottom - y)
        atlas.save(self.clips / (digest + ".png"), compress_level=1)
        self.index["sheets"][digest] = meta
        self.keys[source, key] = digest
        return digest

    def tower_actor(self, role, animations):
        # DefenderCharacter refers to an animation group, NOT a troop level.
        # BomberTower in particular has no deployable character counterpart.
        actor = f"crew/{role}"
        if actor not in self.index["actors"]:
            poses = {}
            for action in ("idle", "attack"):
                anim = animations[role][action]
                source = Path(anim["SWF"]).stem
                keys = [
                    self.timeline(source, f"{anim['ExportName']}_{n}")
                    for n in range(1, 4)
                ]
                if not all(keys):
                    raise ValueError(f"Incomplete tower pose: {role}/{action}")
                poses[action] = keys
            self.index["actors"][actor] = poses
        return actor

    def tower(self, label, key, fields, layers, animations):
        role = fields["DefenderCharacter"]
        actor = self.tower_actor(role, animations)
        count, z = int(fields["DefenderCount"]), int(fields["DefenderZ"])
        scale = int(animations[role]["idle"].get("Scale") or 100) / 100
        # From the 3x3 SC stage centre to the deck, in source pixels. Place
        # the rear archer first, then the two flanking archers in front.
        deck = round(68 - 0.45 * z)
        positions = [(0, deck)]
        if count == 3:
            positions = [(0, deck + 5), (-21, deck + 19), (21, deck + 19)]
        if len(positions) != count:
            raise ValueError(f"Unsupported crew count on {label}")
        pose = self.index["actors"][actor]["idle"][2]
        sheet = self.index["sheets"][pose]
        with Image.open(self.clips / (pose + ".png")) as atlas:
            im = atlas.crop((0, 0, sheet["w"], sheet["h"]))
        gx, gy = sheet["ground"]
        if scale != 1:
            im = im.resize(
                (round(im.width * scale), round(im.height * scale)),
                Image.Resampling.LANCZOS,
            )
        people = [
            (im, (round(x - gx * scale), round(y - gy * scale))) for x, y in positions
        ]
        full, origin = composite(*layers, *people)
        body, _ = composite((Image.new("RGBA", full.size), origin), *layers)
        self.save_still(f"tower-bodies/{key}.png", (body, origin))
        self.registered_boxes[key] = (origin, full.size)
        self.index["settings"][label] = {
            "crew": {
                "actor": actor,
                "count": count,
                "z": z,
                "scale": scale,
                "positions": [[x - origin[0], y - origin[1]] for x, y in positions],
                "actionFrame": int(animations[role]["attack"].get("ActionFrame") or 0),
            }
        }
        return full, origin

    def layered_structures(self):
        sets = animations()
        structures = self.package.sheet("buildings")
        bases = self.package.sheet("building_bases")
        for row in rows("buildings"):
            if row["Name"]:
                first = row
                level = 0
            level += 1
            if int(first["VillageType"] or 0) or first["SWF"] != "sc/buildings.sc":
                continue
            name, key = first["Name"], row["ExportName"]
            fields = {
                field: row[field] or first[field]
                for field in (
                    "DefenderCharacter",
                    "DefenderCount",
                    "DefenderZ",
                    "ExportNameBase",
                )
            }
            base = fields["ExportNameBase"]
            # Keep the original viewer's shadows. These exports contain actual
            # ground artwork, rather than a second copy of the drop shadow.
            decorated = (
                base
                in {
                    "townhall_lvl10_base",
                    "town_hall_lvl18_t1_base",
                    "merged_wizard_tower_lvl1_base",
                    "fireplace_lvl8_base",
                    "fireplace_lvl14_base",
                    "siege_workshop_base",
                }
                or name == "Pet House"
            )
            if not fields["DefenderCharacter"] and not decorated:
                continue
            layers = []
            if decorated:
                self.backdrops[key] = bases.render(base)
                layers.append(self.backdrops[key])
            layers.append(structures.render(key))
            frame = (
                self.tower(f"{name}/{level}", key, fields, layers, sets)
                if fields["DefenderCharacter"]
                else composite(*layers)
            )
            self.save_still(f"layered/{key}.png", frame)
        print(
            "crew",
            len(self.index["settings"]),
            "bases",
            len(self.backdrops),
            flush=True,
        )

    def scenery(self, version):
        self.layered_structures()
        # Keep this optional pack independent of the troop and combat sheets.
        # Only advance a root timeline if it is a known ambient sequence.
        cycles = {
            "Elixir Collector",
            "Gold Mine",
            "Dark Elixir Drill",
            "Hero Hall",
            "Builders Hut",
            "BOBs Hut",
            "Super Wizard Tower",
        }
        nested = {
            "Army Camp",
            "Hidden Tesla",
            "Inferno Tower",
            "Wizard Tower",
            "Blacksmith",
            "Helper Hut",
            "Laboratory",
            "Dark Barracks",
            "Barracks",
            "Siege Workshop",
            "Pet House",
            "Cannon",
        }

        def add(source, key, label, cycle):
            if not source or not key or source + ".sc" not in self.package.paths:
                return
            sheet = self.timeline(source, key, idle=cycle)
            if sheet:
                self.index["buildings"][label] = sheet

        # A new build can bundle several seasons. Without a registered season
        # inventory explicit exports without declaring any season live.
        active = ACTIVE_SEASONAL_DEFENSE.get(version)
        seasons = list(rows("seasonal_defense"))
        season = (season_archetypes(seasons, active) if active else
                  {r["Archetypes"] for r in seasons if r["Archetypes"]})
        choices = {
            r["SpecialAbility"]: r["Name"]
            for r in rows("seasonal_defense_archetypes")
            if r["Name"] in season
        }
        for row in rows("special_abilities"):
            if row["Name"]:
                defense = choices.get(row["Name"])
                stage = 0
            if not defense:
                continue
            stage += 1
            source, key = Path(row["OverrideSWF"]).stem, row["OverrideExportName"]
            if not active and (not source or not key):
                # Some historical records only have a legacy export name.
                continue
            if not self.still(source, key):
                raise ValueError(
                    f"Missing crafted defense: {defense}/{stage}: {source}/{key}"
                )
            # Freeze the mortar's aim and reload tracks, but keep its exhaust.
            # The thrower's nested 60-frame clip is a reload, not an idle.
            if defense != "Goblin Thrower Tower":
                add(
                    source, key, f"{defense}/{stage}", defense == "Minion Hive Launcher"
                )

        for row in rows("buildings"):
            if row["Name"]:
                name, base, level = row["Name"], row["SWF"], 0
            level += 1
            if name not in cycles and name not in nested and name != "Town Hall":
                continue
            source = Path(row["SWF"] or base).stem
            key = row["ExportName"]
            label = f"{name}/{level}"
            if name == "Inferno Tower":
                add(source, row["AlternateExportName"], label + "/multi", False)
                label += "/single"
            add(
                source,
                key,
                label,
                name in cycles or (name == "Town Hall" and level >= 12),
            )
        save_json(self.clips / "scenery-extra.json", self.index)
        print(
            "idle",
            len(self.index["buildings"]),
            "static",
            len(self.static),
            flush=True,
        )

    def structures(self):
        for table in ["buildings", "traps", "hero_flags"]:
            for row in rows(table):
                if row["Name"]:
                    name = row["Name"]
                    src = Path(row.get("SWF") or "").stem
                    level = 0
                level += 1
                source = Path(row.get("SWF") or "").stem or src
                if source not in ("buildings", "buildings2"):
                    continue
                key = row.get("ExportName") or row.get("ExportNameDefault")
                if not key:
                    continue
                self.still(source, key)
                for field in ("AlternateExportName", "ExportNameAir"):
                    self.still(source, row.get(field))
                if name == "Wall":
                    styles = self.walls[level] = {}
                    for style, suffix in [("standard", ""), ("corner", "_corner")]:
                        variants = {}
                        for join in range(4):
                            part = key + suffix + (f"_{join}" if join else "")
                            offset = self.still(source, part)
                            if offset:
                                variants[join] = {
                                    "file": part + ".png",
                                    "x": offset[0],
                                    "y": offset[1],
                                }
                        if variants:
                            styles[style] = variants
                if name in {"Cannon", "Mortar", "Ricochet Cannon"}:
                    # The barrel is a nested 360-frame clip, including on single-frame bases.
                    aim = self.timeline(source, key, poses=range(0, 360, 15))
                    if aim:
                        self.index["buildings"][f"{name}/{level}/aim"] = aim
                if name == "Town Hall" and 12 <= level <= 17:
                    self.weapon(source, key, level)
                damaged = row.get("ExportNameDamaged")
                if damaged and (sheet := self.timeline(source, damaged, rubble=True)):
                    self.index["buildings"][f"{name}/{level}/rubble"] = sheet
        for key in self.package.sheet("buildings").exports:
            if (
                "_angle" in key
                or key.startswith("spell_tower_lvl")
                or key.endswith("_empty")
            ) and "_upgrade" not in key:
                self.still("buildings", key)
        save_json(
            self.out / "reference-sprites/walls/manifest.json", {"levels": self.walls}
        )

    def weapon(self, source, key, level):
        movie = self.package.sheet(source)
        obj = movie.obj(movie.exports[key])
        labels = {f["label"]: i for i, f in enumerate(obj["frames"]) if f["label"]}
        if "active_start" not in labels:
            return
        start = labels["active_start"]
        active = labels.get("active_idle", labels.get("attack_idle"))
        stop = labels.get("attack_end", labels.get("active_end"))
        if active is None or stop is None:
            return
        poses = [0, *range(start, stop + 1)]
        sheet = self.timeline(source, key, poses=poses)
        if sheet:
            self.index["buildings"][f"Town Hall/{level}/weapon"] = sheet
            self.index["sheets"][sheet].update(
                activeFrame=active - start + 1, fires="attack" in labels
            )

    def landscape(self):
        # Register the two SC origins against the viewer's 1024 x 768 scenery frame.
        # Only the middle half of this frame is the playable board.
        out = self.out / "reference-sprites/landscapes"
        out.mkdir(exist_ok=True, parents=True)
        field, _ = self.package.sheet("background_gamearea").render(
            "Player_village_bg", scale=0.8
        )
        field.save(out / "home-ground.webp", quality=94)
        trees, offset = self.package.sheet("background_player").render(
            "Player_Background", scale=0.7
        )
        frame = Image.new("RGBA", (4096, 3072))
        center = (round(1880 * 0.7) - offset[0], round(1200 * 0.7) - offset[1])
        frame.paste(trees, (2048 - center[0], 1536 - center[1]))
        # The outermost strips are unmasked water layers in the source timeline.
        # Fade to the existing blurred backdrop outside the scenery bounds.
        mask = np.zeros((3072, 4096), np.uint8)
        mask[803:2290, 964:3132] = 255
        mask = cv2.blur(mask, (216, 216))
        frame.putalpha(
            Image.fromarray(
                cv2.multiply(np.asarray(frame.getchannel("A")), mask, scale=1 / 255)
            )
        )
        frame.save(out / "home.webp", quality=92)
        preview = field.resize((2048, 1536))
        frame.paste(preview, (1024, 768), preview)
        frame.crop((1050, 760, 3046, 2312)).resize((640, 480)).save(
            out / "home-detail.webp", quality=85
        )

    def icons(self):
        for table in ("characters", "spells", "heroes", "pets"):
            for row in rows(table):
                if row.get("IconSWF") == "sc/ui.sc":
                    self.still("ui", row.get("IconExportName"))

    def projectiles(self):
        items = defaultdict(list)
        for n, row in enumerate(r for r in rows("projectiles") if r["Name"]):
            if row.get("SWF") and row.get("ExportName"):
                items[Path(row["SWF"]).stem].append((6000000 + n, row))
        for source, group in items.items():
            for n, row in group:
                key = row["ExportName"]
                count = int(row.get("DirectionCount") or 0) // 2
                # Named direction sets store the right-hand semicircle. The
                # viewer selects and mirrors these using the sampled velocity.
                # Some direction sets also have a distinct, undirected base export.
                if count:
                    self.still(source, key, projectile=True)
                names = [f"{key}_{i + 1}" for i in range(count)] if count else [key]
                if all(self.still(source, name, projectile=True) for name in names):
                    self.shots[n] = [source, names, row.get("UseRotate") == "TRUE"]
        save_json(self.out / "shots.json", self.shots)

    def units(self):
        sets = animations()
        jobs = defaultdict(list)
        for row in rows("characters"):
            if row["Name"]:
                uid = row["GlobalID"]
                level = 0
            level += 1
            if not uid:
                continue
            for action, anim in sets.get(row.get("Animation"), {}).items():
                source = Path(anim["SWF"]).stem
                if source + ".sc" not in self.package.paths:
                    continue
                jobs[source].append((f"{uid}/{level}", action, anim))
        for source, group in jobs.items():
            print(source, len(group), flush=True)
            for actor, action, anim in group:
                key = anim["ExportName"]
                names = (
                    [key + f"_{i}" for i in range(1, 4)]
                    if anim.get("HasDirections") == "TRUE"
                    else [key]
                )
                try:
                    keys = [self.timeline(source, part) for part in names]
                except (ValueError, KeyError, IndexError) as error:
                    self.errors[source + "/" + key] = str(error)
                    continue
                if not all(keys):
                    continue
                self.index["actors"].setdefault(actor, {})[action] = keys
                if anim.get("ActionFrame"):
                    self.index["settings"].setdefault(actor, {})[action] = {
                        "actionFrame": int(anim["ActionFrame"])
                    }

    def finish(self, *, build=190032022, apk_sha256=None):
        save_json(self.clips / "index.json", self.index)
        save_json(
            self.out / "report.json",
            {
                "errors": self.errors,
                "static": list(self.static),
                "equipment": (self.out / "equipment/index.json").is_file(),
                "build": build,
                "apk_sha256": apk_sha256,
            },
        )
        print(
            "static",
            len(self.static),
            "shots",
            len(self.shots),
            "walls",
            len(self.walls),
            "actors",
            len(self.index["actors"]),
            "sheets",
            len(self.index["sheets"]),
            "errors",
            len(self.errors),
        )


def equipment(package, out, inputs, apk_sha256):
    # Keep UI animations out of the combat sheet inventory and its frame counts.
    table = inputs / "assets/logic/character_items.csv"
    if table.is_file():
        return export_equipment(Importer(package, out, clips="equipment"), table, apk_sha256)


def main():
    global INPUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument(
        "--inputs", type=Path, help="Candidate directory with inputs.json"
    )
    parser.add_argument("--output", type=Path, help="New candidate artwork directory")
    parser.add_argument(
        "--scenery-only",
        action="store_true",
        help="Update village layers, tower crews, idle loops and crafted defenses",
    )
    args = parser.parse_args()
    if bool(args.inputs) != bool(args.output):
        parser.error("Use --inputs and --output together")
    out = args.output or ART
    if args.inputs:
        if args.scenery_only or out.exists() or out.is_symlink():
            parser.error("Candidate imports require a full build in a fresh directory")
        INPUT = args.inputs
    source = json.loads((INPUT / "inputs.json").read_bytes())["source"]
    build = int(source["apk_version_code"])
    if not args.inputs and build != 190032022:
        parser.error("Use a separate output directory for other releases")
    with args.apk.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
        if digest != source["apk_sha256"]:
            parser.error("Expected the same APK used for these inputs")
    if args.inputs:
        out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(args.apk) as z:
        package = Package(z, Path(tmp))
        scenery = Importer(package, out)
        scenery.scenery(source["apk_version"])
        if args.scenery_only:
            report = out / "report.json"
            if report.exists():
                data = json.loads(report.read_bytes())
                data["static"] = list(dict.fromkeys([*data["static"], *scenery.static]))
                save_json(report, data)
            return
        importer = Importer(package, out)
        importer.static.update(scenery.static)
        for task in (
            importer.structures,
            importer.landscape,
            importer.icons,
            importer.projectiles,
            importer.units,
        ):
            print(task.__name__, flush=True)
            task()
        importer.errors.update(scenery.errors)
        if gear := equipment(package, out, INPUT, digest):
            print("equipment", gear[1], flush=True)
        importer.finish(build=build, apk_sha256=digest)


if __name__ == "__main__":
    main()
