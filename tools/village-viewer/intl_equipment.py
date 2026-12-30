"""Hero equipment artwork shared by isolated APK imports and the offline Atlas."""
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re

INDEX = Path("equipment/index.json")
EXTRA = re.compile(r"ui/icon_gear_[A-Z]{2,3}_[A-Za-z0-9_]+")
KEY = re.compile(r"[A-Za-z0-9_-]+/[A-Za-z0-9_-]+")


def digest(path):
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
        return checksum.hexdigest()


def icon_ref(row):
    swf, name = row.get("IconSWF"), row.get("IconExportName")
    if not swf or not name:
        return None
    key = Path(swf).stem + "/" + name
    if not KEY.fullmatch(key) or swf != "sc/" + key.split("/")[0] + ".sc":
        raise ValueError(f"Invalid equipment icon reference: {swf!r}, {name!r}")
    return key


def equipment_rows(table):
    with table.open(encoding="utf-8-sig", newline="") as stream:
        data = csv.DictReader(stream)
        next(data)
        return [row for row in data if row["Name"]]


def still_path(key):
    if not KEY.fullmatch(key):
        raise ValueError(f"Invalid equipment export: {key!r}")
    return Path("reference-sprites") / (key + ".png")


def sheet_path(key):
    if not re.fullmatch(r"[0-9a-f]{20}", key):
        raise ValueError(f"Invalid equipment animation: {key!r}")
    return INDEX.parent / (key + ".png")


def export_equipment(importer, table, apk_sha256):
    """Use the generic SC reader, with idle as the portrait for a labelled clip."""
    base = importer.out
    refs = defaultdict(set)
    for row in equipment_rows(table):
        key = icon_ref(row)
        if key:
            source, name = key.split("/")
            refs[source].add(name)
    images = {}
    for source, names in sorted(refs.items()):
        if source + ".sc" not in importer.package.paths:
            continue
        movie = importer.package.sheet(source)
        # Some art is bundled ahead of (or left over from) a table reference.
        names.update(n for n in movie.exports if EXTRA.fullmatch(source + "/" + n))
        for name in sorted(names):
            key = source + "/" + name
            if name not in movie.exports:
                continue
            path = base / still_path(key)
            frames = movie.obj(movie.exports[name]).get("frames", [])
            labels = {f["label"]: i for i, f in enumerate(frames) if f.get("label")}
            pose = labels.get("idle", 0)
            result = movie.render(name, pose)
            if not result:
                for pose in range(len(frames)):
                    result = movie.render(name, pose)
                    if result:
                        break
            if not result:
                continue
            image, _ = result
            path.parent.mkdir(parents=True, exist_ok=True)
            image.save(path, compress_level=2)
            item = dict(w=image.width, h=image.height, frame=pose, sha256=digest(path))
            if len(frames) > 1:
                sheet = importer.timeline(source, name, max_edge=320)
                if not sheet:
                    raise ValueError(f"Empty equipment timeline: {key}")
                meta = importer.index["sheets"][sheet]
                item["animation"] = dict(key=sheet, labels=labels,
                                         sha256=digest(base / sheet_path(sheet)),
                                         **{k: meta[k] for k in ("w", "h", "frames", "columns", "fps")})
            images[key] = item
    data = dict(version=1, apk_sha256=apk_sha256, table_sha256=digest(table), images=images)
    (base / INDEX).parent.mkdir(parents=True, exist_ok=True)
    (base / INDEX).write_text(json.dumps(data, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    return verify_equipment(base, table, apk_sha256)


def _index(base, table, apk_sha256):
    data = json.loads((base / INDEX).read_bytes())
    if (data["version"], data["apk_sha256"], data["table_sha256"]) != (1, apk_sha256, digest(table)):
        raise ValueError("Equipment package or character_items.csv mismatch")
    images = data["images"]
    rows = equipment_rows(table)
    expected = {icon_ref(row) for row in rows}
    active = [row for row in rows if row.get("Deprecated") != "TRUE"]
    missing = [row["Name"] for row in active if icon_ref(row) not in images]
    if missing:
        raise ValueError("Missing equipment icons: " + ", ".join(missing))
    return images, rows, expected, active


def _checked_file(base, rel, sha):
    path = base / rel
    if (not path.resolve().is_relative_to(base.resolve()) or path.is_symlink()
            or digest(path) != sha):
        raise ValueError(f"Equipment digest mismatch: {rel}")
    return path


def supplemental_icons(root, release):
    """Read only table-linked stills for a pre-equipment import, without Pillow."""
    sha = release["apk_sha256"]
    base = root / "apk-atlas/report/sources" / ("equipment-" + sha)
    if not (base / INDEX).is_file():
        return {}
    table = root / ".tools/intl-inputs" / str(release["apk_version_code"]) / "assets/logic/character_items.csv"
    images, _, _, active = _index(base, table, sha)
    return {key: _checked_file(base, still_path(key), images[key]["sha256"])
            for key in sorted({icon_ref(row) for row in active})}


def verify_equipment(base, table, apk_sha256, *, decode=True):
    """Check every exported file. APK imports also decode the PNGs with Pillow."""
    images, rows, expected, active = _index(base, table, apk_sha256)

    def validate(rel, size, sha):
        path = _checked_file(base, rel, sha)
        if not decode:
            return
        from PIL import Image
        with Image.open(path) as image:
            if image.size != size or image.mode != "RGBA" or not image.getchannel("A").getbbox():
                raise ValueError(f"Empty or invalid equipment PNG: {rel}")

    for key, item in images.items():
        if key not in expected and not EXTRA.fullmatch(key):
            raise ValueError(f"Unrecognised equipment sprite: {key}")
        validate(still_path(key), (item["w"], item["h"]), item["sha256"])
        if anim := item.get("animation"):
            if (anim["columns"] < 1 or anim["frames"] < 2 or anim["fps"] <= 0
                    or not 0 <= item["frame"] < anim["frames"]
                    or any(not 0 <= i < anim["frames"] for i in anim["labels"].values())
                    or anim["labels"].get("idle", item["frame"]) != item["frame"]):
                raise ValueError(f"Invalid equipment timeline: {key}")
            size = (anim["w"] * anim["columns"], anim["h"] * math.ceil(anim["frames"] / anim["columns"]))
            validate(sheet_path(anim["key"]), size, anim["sha256"])
    stats = dict(records=len(rows), active=len(active), deprecated=len(rows)-len(active),
                 linked=sum(icon_ref(row) in images for row in rows),
                 icons=len(images), extra=len(images.keys() - expected),
                 animations=sum("animation" in item for item in images.values()),
                 frames=sum(item.get("animation", {}).get("frames", 0) for item in images.values()))
    return images, stats
