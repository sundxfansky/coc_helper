"""Rebind only Home Village geometry to verified 19.32.18 database definitions."""

import json
from copy import deepcopy

from game_version import INTL_190032019
from jcl_layout import RUNTIME_ALIASES_19, _definition, _placement_with_alias


def home_layout(record, database):
    manifest = json.loads((database / "manifest.json").read_bytes())
    release = manifest["provenance"]
    if (
        release["apk_sha256"] != INTL_190032019["apk_sha256"]
        or release["content_version"] != INTL_190032019["content_version"]
    ):
        raise ValueError("Expected international 19.32.18 layout data")
    if record.get("format") == "json-clash-village":
        source = record["source_layout"]
    elif record.get("format") == "json-clash-layout":
        source = record["layout"]
    else:
        if (
            record["resolution"]["status"] != "resolved"
            or record["village"]["village_type"] != "home"
        ):
            raise ValueError("Expected a resolved Home Village")
        source = record["village"]["layout"]
    layout = deepcopy(source)
    if "town_hall_level" not in layout:
        layout["town_hall_level"] = record["village"]["town_hall_level"]
    if not 1 <= len(layout["objects"]) <= 44**2:
        raise ValueError("Invalid Home layout size")
    # _definition checks both the entity name and the decoded table digest
    # before accepting the old EmptyHeroFlag alias (no GlobalID in its CSV).
    aliases = {
        a["runtime_global_id"]: a
        for a in json.loads(RUNTIME_ALIASES_19.read_bytes())["aliases"]
    }
    definitions = {}
    for i, item in enumerate(layout["objects"]):
        gid = item["data"]["global_id"]
        if type(gid) is not int:
            raise ValueError("Invalid placement ID")
        alias = aliases.get(gid)
        if alias and item["data"]["table"] == "runtime_unmapped":
            item = layout["objects"][i] = _placement_with_alias(item, alias)
        table = item["data"]["table"]
        if table not in ("buildings", "traps", "hero_flags"):
            raise ValueError("Unsupported Home placement")
        key = f"{table}:{gid}"
        item.update(record_index=i, definition_key=key)
        if key not in definitions:
            definitions[key] = _definition(
                table, gid, item["data"]["name"], database, manifest, alias
            )
    return {
        "format": "json-clash-layout",
        "jcl_version": "1.0",
        "resolution": {"status": "resolved"},
        "layout": layout,
        "definitions": definitions,
        "provenance": {
            "source_apk_sha256": release["apk_sha256"],
            "source_content_version": release["content_version"],
            "geometry_source": record.get("provenance", {}),
        },
    }
