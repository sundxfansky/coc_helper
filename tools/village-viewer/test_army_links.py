"""CopyArmy import, including attachment registry gaps and shared castle stock."""

import unittest
from pathlib import Path

import serve
from armies import BUILD, DATABASE, import_army_link
from attack_plan import CASTLE_DATA, battle_army, compile_attack
from composition_library import CompositionLibrary
from live_battle import LiveOrders
from localization import MessageError
from recorded_replay import recording_inventory, recording_orders

LINK = "https://link.clashofclans.com/cn?action=CopyArmy&army="
CODE = ("h0p8e8_14-2p7e24_19-1p3e39_48-7p4e52_60"
        "i4x58-2x188d2x98u8x147-2x109-1x97-2x188s5x98-1x120")
ICE, LAUNCHER, REVIVE = 4_000_058, 4_000_188, 26_000_098


class ArmyLinkTests(unittest.TestCase):
    def setUp(self):
        # Small synthetic catalogue so a checkout without the local APK can run the tests.
        self.library = object.__new__(CompositionLibrary)
        self.library.garrison_capacity = 60
        self.library._castle_spells = [(1, 0, 4)]
        groups = self.library.groups = {name: {} for name in
                                        ("units", "spells", "sieges", "squads", "heroes", "equipment", "pets")}

        def item(group, identity, **values):
            groups[group][identity] = {"id": identity, "name": str(identity), "levels": [1, 2],
                                       "nativeLevels": {1: 1, 2: 3}, **values}

        for identity in (4_000_000, ICE, 4_000_147, 4_000_109, 4_000_097):
            item("units", identity, space=15)
        item("sieges", LAUNCHER)
        item("spells", REVIVE, space=2)
        item("spells", 26_000_120, space=1)
        for hero, pet, first, second in ((0, 8, 8, 14), (1, 3, 39, 48), (2, 7, 24, 19), (7, 4, 52, 60)):
            item("heroes", f"h{hero}", nativeId=28_000_000 + hero, slots=2)
            item("pets", f"p{pet}", nativeId=73_000_000 + pet)
            for gear in (first, second):
                item("equipment", f"e{gear}", nativeId=90_000_000 + gear, owners=[f"h{hero}"])

    def parse(self, code):
        return import_army_link(LINK + code, self.library)["composition"]

    def test_link_uses_registry_ids_and_preserves_order(self):
        army = self.parse(CODE)
        self.assertEqual(army["format_version"], 2)
        self.assertEqual([(h["id"], h["pet"]["id"], [e["id"] for e in h["equipment"]]) for h in army["heroes"]],
                         [("h0", "p8", ["e8", "e14"]), ("h2", "p7", ["e24", "e19"]),
                          ("h1", "p3", ["e39", "e48"]), ("h7", "p4", ["e52", "e60"])])
        self.assertEqual([h["level"] for h in army["heroes"]], [2] * 4)
        self.assertEqual([u["count"] for u in army["units"]], [8, 2, 1])
        self.assertEqual(army["castle"]["units"], [{"id": ICE, "level": 2, "count": 4}])
        self.assertEqual(army["castle"]["sieges"], army["sieges"])
        self.assertEqual([s["count"] for s in battle_army(army)["spells"]], [7, 1])
        self.assertEqual(army["spells"][0]["count"], 5)
        self.assertEqual(army["castle"]["spells"][0]["count"], 2)

    def test_legacy_and_optional_fields(self):
        self.assertEqual(self.parse("u2x0"), {"format_version": 1, "units": [
            {"source_id": 4_000_000, "level": 3, "count": 2}]})
        army = self.parse("u2x0h0-1e39-7p4d1x120i1x188")
        self.assertEqual(army["heroes"][0]["equipment"], [])
        self.assertNotIn("pet", army["heroes"][1])
        self.assertEqual(army["heroes"][2]["pet"]["id"], "p4")
        self.assertEqual(battle_army(army)["sieges"][0]["id"], LAUNCHER)
        self.assertEqual(battle_army(army)["spells"][0]["id"], 26_000_120)

    def test_malformed_or_unavailable_items_do_not_silently_change_the_army(self):
        for code in ("", "u1x0u1x0", "u1x0&army=", "u0x0", "u401x0", "u2x0-1x0", "u1x0s", "u1x0d3x98",
                     "u1x0i5x58", "u1x0h0e8_", "h0e39u1x0", "h0p8-2p8u1x0", "h0-0u1x0", "h5u1x0",
                     "h0e8_8u1x0", "h0p99u1x0", "u1x9999", "u1x0s1x9999", "u1x0!"):
            with self.subTest(code=code), self.assertRaises(MessageError):
                self.parse(code)
        for url in (None, LINK.replace("https", "http") + "u1x0", LINK.replace(".com", ".com.example") + "u1x0",
                    LINK.replace("CopyArmy", "OpenLayout") + "u1x0"):
            with self.subTest(url=url), self.assertRaises(MessageError):
                import_army_link(url, self.library)

    def test_castle_and_siege_are_alternatives_in_both_modes(self):
        army = self.parse(CODE)
        choices = [("castle", CASTLE_DATA), ("siege", LAUNCHER)]
        for first, second in (choices, choices[::-1]):
            live = LiveOrders(army, self.library, castle=True)
            self.assertEqual(live.remaining["spell", REVIVE], 7)
            self.assertEqual(live.remaining["siege", LAUNCHER], 1)
            live.consume(*first)
            self.assertEqual(live.remaining[second], 0)
            orders = [{"kind": kind, "source_id": source, "second": i, "x": 0, "y": 0, "count": 1}
                      for i, (kind, source) in enumerate((first, second))]
            with self.assertRaises(MessageError):
                live.compile(orders[1], 1)
            with self.assertRaises(MessageError):
                compile_attack({}, {"objects": []}, army, orders, self.library)


@unittest.skipUnless(BUILD == "19.32.21" and (DATABASE / "manifest.json").is_file(), "Requires international 19.32.21 data")
class PreparedArmyLinkTests(unittest.TestCase):
    def test_planned_and_live_attacks_use_the_imported_loadout(self):
        library = CompositionLibrary(Path("no-saved-armies"), serve.Sprites(None, None))
        army = import_army_link(LINK + CODE, library)["composition"]
        self.assertEqual([h["id"] for h in army["heroes"]],
                         ["Barbarian King", "Grand Warden", "Archer Queen", "Dragon Duke"])
        for kind, source in (("castle", CASTLE_DATA), ("siege", LAUNCHER)):
            document = {"attacker": {}, "end_tick": 100}
            orders = [{"kind": kind, "source_id": source, "second": 1, "x": 2, "y": 2, "count": 1}]
            events = compile_attack(document, {"objects": []}, army, orders, library, equipment_town_hall=19)
            self.assertEqual(recording_orders(document, library.groups), events)
            self.assertEqual(len(recording_inventory(document, events, library.groups)["spends"]), 1)
            live = {}
            LiveOrders(army, library, castle=True, equipment_town_hall=19).populate(live)
            for avatar in (document["attacker"], live):
                self.assertEqual(avatar["alliance_units"], [{"id": ICE, "cnt": 4, "lvl": 8}])
                self.assertEqual(avatar["home_village_hero_line_up"], [28_000_000, 28_000_002, 28_000_001, 28_000_007])
                self.assertEqual([row["s"] for row in avatar["pets"]], [73_000_008, 73_000_007, 73_000_003, 73_000_004])
                self.assertEqual([v - 90_000_000 for v in avatar["character_item_claimed"]], [8, 14, 24, 19, 39, 48, 52, 60])
                self.assertEqual(avatar["spells"][0], {"id": REVIVE, "cnt": 7})
