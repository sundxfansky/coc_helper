"""Read legacy camp armies and official CopyArmy links."""

import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from localization import MessageError
from game_version import INTL_RELEASES, VIEWER_RELEASE as PROVENANCE


ROOT = Path(__file__).resolve().parents[2]
BUILD = PROVENANCE["apk_version"]
INTERNATIONAL = PROVENANCE in INTL_RELEASES
DATA_ROOT = ROOT / (f".tools/intl-inputs/{PROVENANCE['apk_version_code']}" if INTERNATIONAL
                    else f"extracts/derived/game-data-{BUILD}")
DATABASE = DATA_ROOT / "game_database"
TROOPS = DATABASE / "troops"
MAX_UNITS = 400
TROOP_BASE = 4_000_000
SPELL_BASE = 26_000_000
COUNTED_ENTRY = re.compile(r"([0-9]{1,3})x([0-9]{1,5})")
HERO_ENTRY = re.compile(r"([0-9]{1,5})(?:p([0-9]{1,5}))?(?:e([0-9]{1,5}(?:_[0-9]{1,5})?))?")
CAMP_BUILDINGS = {"Barracks", "Dark Barracks"}


def is_camp_troop(fields):
    housing = fields["HousingSpace"]
    return (fields["VillageType"] in ("", "0") and fields["ProductionBuilding"] in CAMP_BUILDINGS
            and housing.isdecimal() and int(housing) > 0 and fields["DisableProduction"] != "TRUE")


@lru_cache(maxsize=256)
def troop_entity(source_id):
    files = list(TROOPS.glob(f"{source_id}-*.json"))
    if len(files) != 1:
        return None
    return json.loads(files[0].read_bytes())


@lru_cache(maxsize=256)
def troop_info(source_id):
    entity = troop_entity(source_id)
    if entity is None:
        return None
    first = entity["rows"][0]["raw_fields"]
    return entity["identity"]["name"], len(entity["rows"]), is_camp_troop(first)


def read_army(composition):
    if not isinstance(composition, dict) or type(composition.get("format_version")) is not int:
        raise MessageError("composition_format")
    rows = composition.get("units")
    if composition["format_version"] != 1 or not isinstance(rows, list) or not 1 <= len(rows) <= MAX_UNITS:
        raise MessageError("composition_format")
    if any(composition.get(key) for key in ("spells", "heroes", "sieges", "reinforcements", "squads")):
        raise MessageError("composition_camp_only")
    units = {}
    for troop in rows:
        if not isinstance(troop, dict):
            raise MessageError("composition_values")
        source_id, level, count = (troop.get(key) for key in ("source_id", "level", "count"))
        if any(type(value) is not int or value <= 0 for value in (source_id, level, count)):
            raise MessageError("composition_values")
        info = troop_info(source_id) if TROOP_BASE <= source_id < TROOP_BASE + 1_000_000 else None
        if not info or not info[2]:
            raise MessageError("unsupported_troop_type")
        if source_id in units or level > info[1]:
            raise MessageError("unsupported_troop_level", id=source_id, level=level)
        units[source_id] = (level, count)
    if sum(count for _, count in units.values()) > MAX_UNITS:
        raise MessageError("troop_count_limit", max_units=MAX_UNITS)
    return units


def army_sections(value):
    if not isinstance(value, str) or len(value) > 4096:
        raise MessageError("army_link_invalid")
    try:
        url = urlsplit(value.strip())
        query = parse_qs(url.query, max_num_fields=16, keep_blank_values=True)
    except ValueError as error:
        raise MessageError("army_link_invalid") from error
    sections = query.get("army", [])
    if url.scheme != "https" or url.netloc != "link.clashofclans.com" or query.get("action") != ["CopyArmy"] or len(sections) != 1:
        raise MessageError("army_link_invalid")
    # Each section can occur once. Keep the order within a section, especially the hero lineup.
    prefix, *parts = re.split(r"([hidus])", sections[0])
    if prefix or not parts:
        raise MessageError("army_link_invalid")
    result = {}
    for key, entries in zip(parts[::2], parts[1::2], strict=True):
        if key in result or not entries:
            raise MessageError("army_link_invalid")
        result[key] = entries.split("-")
    return result


def import_army_link(value, library):
    sections = army_sections(value)
    groups = library.groups
    # Share codes use registry offsets, including gaps left by non-playable rows.
    registry = {group: {row["nativeId"] % 1_000_000: row for row in groups[group].values()}
                for group in ("heroes", "pets", "equipment")}

    def pick(group, index):
        item = registry[group].get(int(index))
        if item is None:
            raise MessageError("army_link_unknown_item", index=index)
        return {"id": item["id"], "level": max(item["levels"])}

    heroes = []
    for entry in sections.get("h", []):
        match = HERO_ENTRY.fullmatch(entry)
        if not match:
            raise MessageError("army_link_invalid")
        identity, pet, gear = match.groups()
        hero = pick("heroes", identity)
        if pet is not None:
            hero["pet"] = pick("pets", pet)
        if gear:
            hero["equipment"] = [pick("equipment", item) for item in gear.split("_")]
        heroes.append(hero)

    # u/s are trained troops and spells. i/d are the Clan Castle's own inventory.
    # Siege machines use troop IDs and can appear in both inventories.
    army = {"format_version": 2, "heroes": heroes, "units": [], "spells": [], "sieges": []}
    castle = {"units": [], "spells": [], "sieges": []}
    for key, target in (("u", army), ("s", army), ("i", castle), ("d", castle)):
        for entry in sections.get(key, []):
            match = COUNTED_ENTRY.fullmatch(entry)
            if not match:
                raise MessageError("army_link_invalid")
            count, index = map(int, match.groups())
            if key in ("s", "d"):
                source, group = SPELL_BASE + index, "spells"
            else:
                source = TROOP_BASE + index
                group = "sieges" if source in groups["sieges"] else "units"
            item = groups[group].get(source)
            if not count:
                raise MessageError("army_link_invalid")
            if item is None:
                raise MessageError("army_link_unknown_item", index=index)
            target[group].append({"id": source, "level": max(item["levels"]), "count": count})
    if not army["units"]:
        raise MessageError("army_link_no_camp")
    if sum(unit["count"] for unit in army["units"]) > MAX_UNITS:
        raise MessageError("troop_count_limit", max_units=MAX_UNITS)
    if any(castle.values()):
        army["castle"] = castle
    composition = library.normalize(army)
    lead = max(army["units"], key=lambda unit: unit["count"])
    # Preserve the camp-only format, including its native (not visual) level numbers.
    if len(sections) == 1 and not army["sieges"]:
        composition = {"format_version": 1, "units": [
            {"source_id": row["id"], "level": groups["units"][row["id"]]["nativeLevels"][row["level"]],
             "count": row["count"]} for row in army["units"]
        ]}
    return {"composition": composition, "lead": groups["units"][lead["id"]]["name"], "hasExtras": False}
