"""Static display hints from the local extract. These are not combat observations."""

import csv
from functools import lru_cache
from pathlib import Path

from armies import DATA_ROOT, INTERNATIONAL

DECODED = DATA_ROOT / ("assets" if INTERNATIONAL else "decoded")


def table_path(root, section, name):
    if root.name == "assets":
        return root / ("csv" if section == "client" else section) / f"{name}.csv"
    return root / section / f"{name}.csv.decoded"

# Only infer a broad paint style. Neither the name nor the arc proves a hit.
PROJECTILE_STYLES = (
    ("heal", ("heal", "phoenixresurrect", "herorevive")),
    ("wind", ("airblaster",)),
    ("frost", ("frost", "icewizard", "iceminion", "icytinyhound")),
    ("bolt", ("xbow", "nailammo")),
    ("arrow", ("arrow", "archer", "javelin", "spear")),
    ("missile", ("firework", "firecracker", "dragonrider", "airtrapballoon",
                 "airdefenceballoon", "largedarkelixirballoon", "rocketartillery")),
    ("mortar", ("mortar", "scattershot", "bombtower", "artillery", "barrel",
                "siegezeppelin", "yetimitejump", "catapult", "football", "bomber",
                "bouncingbomb", "th17cannon", "guardianeagle")),
    ("cannon", ("cannon",)),
    ("fire", ("fire", "phoenix", "gatling", "dragon", "flame", "lava", "inferno")),
    ("magic", ("wizard", "witch", "monolith", "gargoyle", "warden", "spelltower",
               "minion", "guardianranged", "revengetower", "sneezy", "fennec", "darkorb")),
)
IMMUNITIES = {
    "ImmunitySiegeMachines": "siege", "ImmunityHeroes": "hero",
    "ImmunityOtherCharacters": "other", "ImmunityGuardians": "guardian",
    "ImmunityTotems": "totem", "ImmunityWalls": "wall", "ImmunityTH_CC": "thCc",
    "ImmunityStorages": "storage", "ImmunityOtherBuildings": "building",
}


def _groups(decoded, table):
    """Keep disabled and non-home rows as they count towards registry indices."""
    path = table_path(decoded, "logic", table)
    if not path.is_file():
        return
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        next(reader, None)  # column types
        group = []
        for row in reader:
            if row.get("Name") and group:
                yield group
                group = []
            if group or row.get("Name"):
                group.append(row)
        if group:
            yield group


@lru_cache(maxsize=2)
def equipment_powers(decoded=DECODED):
    """Manual equipment uses and time between inputs, keyed by native item id."""
    abilities = {rows[0]["Name"]: rows for rows in _groups(decoded, "special_abilities")
                 if rows[0].get("ActiveAfterPlayerInput") == "TRUE"}
    if not abilities:
        return {}
    spells = {rows[0]["Name"]: int(rows[0]["GlobalID"]) for rows in _groups(decoded, "spells")
              if rows[0].get("GlobalID")}
    powers = {}
    for i, rows in enumerate(_groups(decoded, "character_items")):
        ability = abilities.get(rows[0].get("MainAbilities"))
        power = powers[90_000_000 + i] = {"uses": 0}
        if not ability:
            continue
        first = ability[0]
        power["uses"] = int(first.get("MaxActivations") or 1)
        if aura := spells.get(first.get("AuraSpell") or first.get("SelfSpell")):
            power["aura"] = aura
        if power["uses"] <= 1:
            continue
        # Gear levels and special-ability levels advance on different schedules.
        intervals, fields = {}, {}
        for row in ability:
            fields.update({k: v for k, v in row.items() if v})
            cooldown = int(fields.get("ActivationCooldown", 0))
            if fields.get("TriggerCooldownOnDeactivation") == "TRUE":
                cooldown += int(fields.get("DeactivateAfterTime", 0))
            intervals[fields["Level"]] = cooldown
        power["intervalMs"] = {int(row["Level"]): intervals[row["MainAbilityLevels"]] for row in rows}
    return powers


def _poses(decoded):
    """A clip may exist even when the viewer has only a still portrait."""
    path = table_path(decoded, "client", "animations")
    poses = {}
    if path.is_file():
        with path.open(encoding="utf-8-sig", newline="") as stream:
            current = None
            for row in csv.reader(stream):
                if not row:
                    continue
                # Each block starts with an animation set name, then has its own
                # column schema. Only the motion name in column two is shared.
                if row[0]:
                    current = poses.setdefault(row[0], set())
                elif current is not None and len(row) > 1 and row[1] in (
                    "walk", "idle", "attack", "celebrate", "die", "jump", "spawn"
                ):
                    current.add(row[1])
    return poses


def _flag(out, key, value):
    if value in ("TRUE", "FALSE"):
        out[key] = value == "TRUE"


def _actor(group, kind, guardians, skins, poses):
    row = group[0]
    if row.get("ProductionBuilding") == "Siege Workshop":
        kind = "siege"
    out = {"kind": kind}
    _flag(out, "flying", row.get("IsFlying"))
    if row.get("HasAltMode") == "TRUE":
        _flag(out, "altFlying", row.get("AltModeFlying"))
    for source, key in (("IsTotem", "totem"), ("IsUnderground", "underground"),
                        ("ImmuneToHealing", "immuneHealing"),
                        ("IgnoreDamageOnlyBoosts", "ignoreDamageOnlyBoosts")):
        if row.get(source) == "TRUE":
            out[key] = True
    if row["Name"] in guardians:
        out["guardian"] = True

    # Housing space is a weak size cue, not a collision or effect radius.
    for source, key in (("HousingSpace", "housing"), ("Speed", "speed"), ("AttackSpeed", "attackMs")):
        if row.get(source) and all(not r.get(source) or r[source] == row[source] for r in group):
            out[key] = int(row[source])
    if row.get("Scale"):
        out["scale"] = int(row["Scale"]) / 100
    level = "TroopLevel" if kind == "pet" else "VisualLevel"
    if all(r.get(level) for r in group):
        out["visualLevels"] = [int(r[level]) for r in group]  # zero-based native level

    # Union of available pose names across levels and default skin modes.
    animations = {r["Animation"] for r in group if r.get("Animation")}
    skin = skins.get(row.get("DefaultSkin"))
    if skin:
        animations.update((skin.get("Animation"), skin.get("AltAnimation")))
    available = {pose for name in animations for pose in poses.get(name, ())}
    if available:
        out["poses"] = sorted(available)
    return out


def _projectile(row):
    name = "".join(c for c in row["Name"].lower() if c.isalnum())
    family = next((style for style, words in PROJECTILE_STYLES if any(w in name for w in words)), "unknown")
    out = {"family": family}
    _flag(out, "ballistic", row.get("IsBallistic"))
    # Normalize to hundredths for presentation. These are not observed z coordinates.
    for source, key in (("Scale", "scale"), ("StartHeight", "startHeight"), ("BallisticHeight", "arcHeight")):
        if row.get(source):
            out[key] = int(row[source]) / 100
    if int(row.get("FixedTravelTime") or 0) > 0:
        out["fixedMs"] = int(row["FixedTravelTime"])
    return out


def trial_projectiles(kind, decoded=DECODED):
    """Use each village's own projectile registry, including disabled rows."""
    capital = kind == "capital"
    prefix = "capital_" if capital else ""
    base = 78_000_000 if capital else 6_000_000
    names, hints = {}, {}
    for i, group in enumerate(_groups(decoded, prefix + "projectiles")):
        name = group[0]["Name"]
        names[name] = base + i
        hint = hints[base + i] = _projectile(group[0])
        if hint["family"] == "unknown":
            for word, style in (("Blast Bow", "bolt"), ("Rocket", "missile"), ("Air Bomb", "mortar"),
                                ("Reflector", "magic"), ("Capital Hall", "mortar"), ("LogTrap", "log")):
                if word in name:
                    hint["family"] = style
                    break
    for group in _groups(decoded, prefix + "buildings"):
        name = group[0]["Name"]
        if not capital and not name.startswith("BB "):
            continue
        for row in group:
            for key in ("Projectile", "AltProjectile"):
                for shot in (row.get(key) or "").split(";"):
                    if shot in names:
                        owners = hints[names[shot]].setdefault("buildings", [])
                        if name.removeprefix("BB ") not in owners:
                            owners.append(name.removeprefix("BB "))
    return hints


def _spell(row):
    out = {}
    immune = [key for source, key in IMMUNITIES.items() if row.get(source) == "TRUE"]
    if immune:
        out["immune"] = immune
    # BoostDefenders alone cannot identify a side in a battle with defensive spells.
    _flag(out, "boostDefenders", row.get("BoostDefenders"))
    _flag(out, "poisonAir", row.get("PoisonAffectAir"))
    _flag(out, "excludeOwner", row.get("DoesNotAffectOwner"))
    return out


def shot_sources(decoded=DECODED):
    """Possible owners from the tables. The viewer must also check origin and direction."""
    projectiles = {g[0]["Name"]: 6_000_000 + i for i, g in enumerate(_groups(decoded, "projectiles"))}
    sources = {}
    summons = {}
    characters = {g[0]["Name"]: int(g[0]["GlobalID"]) for g in _groups(decoded, "characters")
                  if g[0].get("GlobalID")}
    for table, base in (("buildings", None), ("characters", None), ("heroes", 28_000_000), ("pets", 73_000_000)):
        category = "buildings" if table == "buildings" else "actors"
        for i, group in enumerate(_groups(decoded, table)):
            name = group[0]["Name"]
            owner = name if table == "buildings" else base+i if base else characters.get(name)
            if not owner:
                continue
            for row in group:
                if category == "actors" and row.get("SummonTroop") in characters:
                    summons[owner] = characters[row["SummonTroop"]]
                for field in ("Projectile", "AltProjectile"):
                    for projectile in (row.get(field) or "").split(";"):
                        if projectile in projectiles:
                            source = sources.setdefault(projectiles[projectile], {}).setdefault(category, [])
                            if owner not in source:
                                source.append(owner)
    return {"sources": sources, "summons": summons}


def build_battle_catalogue(decoded=DECODED):
    """Build once in the viewer. Missing optional tables yield no hints."""
    decoded = Path(decoded)
    guardians = {r["CharacterDatas"] for group in _groups(decoded, "guardians")
                 for r in group if r.get("CharacterDatas")}
    skins = {g[0]["Name"]: g[0] for g in _groups(decoded, "skins")}
    poses = _poses(decoded)
    actors = {}
    for table, kind, base in (("characters", "troop", None), ("heroes", "hero", 28_000_000),
                              ("pets", "pet", 73_000_000)):
        for index, group in enumerate(_groups(decoded, table)):
            if base is None and not group[0].get("GlobalID"):
                continue
            type_id = base + index if base is not None else int(group[0]["GlobalID"])
            actors[type_id] = _actor(group, kind, guardians, skins, poses)
    projectiles = {6_000_000 + i: _projectile(g[0]) for i, g in enumerate(_groups(decoded, "projectiles"))}
    spells = {int(g[0]["GlobalID"]): _spell(g[0]) for g in _groups(decoded, "spells") if g[0].get("GlobalID")}
    return {"actors": actors, "projectiles": projectiles, "spells": spells}
