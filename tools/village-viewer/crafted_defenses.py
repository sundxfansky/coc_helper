"""Seasonal defense and module choices from the pinned game-data export."""

import json
from functools import lru_cache

from armies import DATABASE
from game_version import ACTIVE_SEASONAL_DEFENSE, VIEWER_RELEASE
from localization import MessageError


CRAFTING_STATION = 1_000_097
# Native table identifiers for the pinned game-data export.
NATIVE_TABLES = {
    "seasonal_defense": 101_000_000,
    "seasonal_defense_modules": 102_000_000,
    "seasonal_defense_archetypes": 103_000_000,
    "special_abilities": 86_000_000,
}


def _records(table):
    records = (json.loads(path.read_bytes()) for path in (DATABASE / table).glob("*.json")
               if not path.name.startswith("_"))
    ordered = sorted(records, key=lambda record: record["identity"]["record_start_csv_row"])
    return {record["identity"]["name"]: (NATIVE_TABLES[table] + index, _fields(record))
            for index, record in enumerate(ordered)}


def _fields(record):
    return [row["raw_fields"] for row in record["rows"]]


def season_archetypes(season_records, active_season=None):
    """Return archetypes for the active event, not the last future row in the bundle."""
    grouped = {}
    current = None
    for row in season_records:
        fields = row.get("raw_fields", row)
        if fields.get("Name"):
            current = fields["Name"]
            grouped[current] = []
        if current is not None and fields.get("Archetypes"):
            grouped[current].append(fields["Archetypes"])
    if active_season is None:
        active_season = ACTIVE_SEASONAL_DEFENSE.get(VIEWER_RELEASE["apk_version"])
    if active_season is None:
        active_season = next(reversed(grouped), None)
    if active_season not in grouped:
        raise ValueError(f"Active seasonal defense {active_season!r} is absent from game data")
    return grouped[active_season]


@lru_cache(maxsize=1)
def _season_choices():
    seasons = _records("seasonal_defense")
    if not seasons:
        raise ValueError("No seasonal defense records in the pinned game database")
    active = ACTIVE_SEASONAL_DEFENSE.get(VIEWER_RELEASE["apk_version"])
    season_id, season = seasons[active] if active else next(reversed(seasons.values()))
    archetypes = _records("seasonal_defense_archetypes")
    modules = _records("seasonal_defense_modules")
    abilities = _records("special_abilities")
    choices = {}
    for row in season:
        name = row["Archetypes"]
        archetype_id, (details,) = archetypes[name]
        ability_id, stages = abilities[details["SpecialAbility"]]
        selected_modules = details["Modules"].split(";")
        health_ability = modules[selected_modules[0]][1][0]["SpecialAbility"]
        choices[name] = {
            "season_id": season_id,
            "archetype_id": archetype_id,
            "ability_id": ability_id,
            "module_ids": [modules[module][0] for module in selected_modules],
            "thresholds": [int(level) for level in details["TotalModuleLevelThresholds"].split(";")],
            "stages": [(stage["OverrideSWF"], stage["OverrideExportName"]) for stage in stages],
            "hitpoints": [int(row["HealthOverride"]) for row in abilities[health_ability][1]],
            "modules": [[int(row["TownHallLevel"]) for row in modules[module][1]]
                        for module in selected_modules],
        }
    return choices


def crafted_catalogue(town_hall):
    choices = {}
    for name, entry in _season_choices().items():
        modules = [[level for level, required in enumerate(gates, 1) if required <= town_hall]
                   for gates in entry["modules"]]
        if all(modules):
            choices[name] = {**entry, "modules": modules}
    return choices


def checked_crafted_choice(value, choices):
    if value is None:
        return None
    if (not isinstance(value, dict) or set(value) != {"id", "levels"} or not isinstance(value["id"], str)
            or value["id"] not in choices or not isinstance(value["levels"], list)):
        raise MessageError("defense_invalid_profile")
    modules = choices[value["id"]]["modules"]
    if len(value["levels"]) != len(modules) or any(
            type(level) is not int or level not in available for level, available in zip(value["levels"], modules)):
        raise MessageError("defense_invalid_profile")
    return value


def crafted_replay_fields(choice):
    entry = _season_choices()[choice["id"]]
    return {
        # Layout 0 selects the special ability. The module list belongs to the archetype record.
        "m_currentArchetype_0": entry["ability_id"],
        "m_pSeasonalDefenseData": entry["season_id"],
        "m_archetypes": [{
            "m_pArchetypeData": entry["archetype_id"],
            "m_modules": [{"slot": {"id": module, "cnt": level - 1}}
                          for module, level in zip(entry["module_ids"], choice["levels"], strict=True)],
        }],
    }
