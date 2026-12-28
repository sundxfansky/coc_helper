"""Recover troop geometry for the international 19.32.18 battle atlas."""

import csv
import json
import math
from fractions import Fraction
from functools import lru_cache
from statistics import median

from battle_catalogue import DECODED, _groups, table_path


# The original exporter limited cells to 112 px and retained the scaled
# ground point, but omitted the source span. Where both coordinates have
# common factors, several source sizes give the same ground point. These
# ambiguities were checked against the 190032019 source frames. Newly
# exported sheets carry sourceSpan and need no reconstruction.
_LEGACY_SPANS = {
    "chr_air_troop_launcher": {151: 302, 154: 308},
    "chr_balloon": {128: 192, 130: 195},
    "chr_battle_blimp": {127: 254},
    "chr_electro_dragon": {112: 560, 279: 558},
    "chr_giant_april25": {128: 192},
    "chr_grave_golem": {114: 171},
    "chr_hasty_balloon": {124: 248},
    "chr_lavaloon": {112: 266},
    "chr_siege_machine_drill": {114: 133},
    "chr_stone_slammer": {142: 284, 147: 294, 162: 324, 216: 324},
    "chr_super_yeti": {117: 156},
    "chr_thrower": {144: 216},
    "chr_totem_thrower": {116: 145},
}


def source_span(sheet):
    if "sourceSpan" in sheet:
        return sheet["sourceSpan"]
    span = max(sheet["w"], sheet["h"])
    if span < 112 or not sheet.get("ground"):
        return span
    # Both original offsets were integers multiplied by 112 / span.
    denominators = [Fraction(g / 112).limit_denominator(1024).denominator for g in sheet["ground"]]
    step = math.lcm(*denominators)
    minimum = math.ceil(112 / step) * step
    if minimum > 1024:
        return span
    family, _, name = sheet.get("source", "").partition("/")
    if family == "chr_thrower" and name == "thrower_lvl4_attack1_3":
        return 160
    return _LEGACY_SPANS.get(family, {}).get(minimum, minimum)


def animation_scales(decoded):
    path = table_path(decoded, "client", "animations")
    result = {}
    if path.is_file():
        with path.open(encoding="utf-8-sig", newline="") as stream:
            fields, group = [], {}
            for row in csv.reader(stream):
                if not row:
                    continue
                if row[0]:
                    group = result.setdefault(row[0], {})
                elif len(row) > 1 and row[1] == "Name":
                    fields = row
                elif len(row) > 1:
                    values = dict(zip(fields, row))
                    scale = values.get("Scale") or "100"
                    if scale.isdecimal() and values.get("SWF") and values.get("ExportName"):
                        group.setdefault(row[1], int(scale) / 100)
    return result


def prepare_troops(pack, decoded=DECODED):
    """Annotate only the in-memory actor index. The installed atlas stays read-only."""
    actors, sheets = pack["actors"], pack["sheets"]
    settings = pack.setdefault("settings", {})
    animations = animation_scales(decoded)
    spans = {}
    for group in _groups(decoded, "characters"):
        identity = group[0].get("GlobalID")
        if not identity:
            continue
        source = None
        scale = 1
        for level, row in enumerate(group, 1):
            key = f"{identity}/{level}"
            if row.get("Scale"):
                scale = int(row["Scale"]) / 100
            if row.get("Animation"):
                source = key
                factors = animations.get(row["Animation"], {})
            if source not in actors:
                continue
            # Blank animation cells inherit the previous level. Most super
            # troops share a single animation set across all their levels.
            poses = actors.setdefault(key, actors[source])
            options = settings.setdefault(key, settings.get(source, {}).copy())
            options["scales"] = {name: round(scale * factors.get(name, 1), 4) for name in poses}
            for keys in poses.values():
                for frame in keys:
                    sheet = sheets.get(frame)
                    if sheet and sheet.get("ground") and "sourceSpan" not in sheet:
                        sheet["sourceSpan"] = source_span(sheet)
            # A still portrait has no baked elevation or animation envelope.
            # Use its neutral width for air, and the larger body axis for land.
            action = "idle" if poses.get("idle") else "walk"
            sizes = []
            for frame in poses.get(action, ()):
                sheet = sheets.get(frame)
                if not sheet or not sheet.get("ground"):
                    continue
                width = sheet["w"]
                body = width if group[0].get("IsFlying") == "TRUE" else max(width, sheet["ground"][1])
                sizes.append(body * sheet["sourceSpan"] / max(width, sheet["h"]))
            if sizes:
                spans.setdefault(int(identity), {})[level] = round(median(sizes) * options["scales"][action], 2)
    return spans


@lru_cache(maxsize=1)
def troop_pack(path, version):
    pack = json.loads(path.read_bytes())
    if not isinstance(pack, dict) or pack.get("version") != 1 or not pack.get("actors") or not pack.get("sheets"):
        return pack, {}
    return pack, prepare_troops(pack)
