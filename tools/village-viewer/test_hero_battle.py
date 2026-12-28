"""International hero deployment, ability and Revive regressions."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_live_clock import Clock, Pool
from attack_plan import CAST_SPELL, HERO_ABILITY, REVIVE_SPELL, compile_attack, hero_power
from battle_catalogue import equipment_powers
from battle_signals import BattleSignals, replay_signals
from hero_state import card_capture, keep_display_layers, replay_hero_frames
from replay_view import ReplayView
from live_battle import LiveBattle, LiveOrders
from localization import MessageError

KING = "Barbarian King"
KING_ID = 28_000_000
AXE = 90_000_063
STORM = 26_000_148
REVIVE = {"kind": "spell", "source_id": REVIVE_SPELL, "target_hero": KING}
DROP = {"kind": "hero", "source_id": KING, "x": 1, "y": 2}
CAST = {"kind": "hero_ability", "source_id": KING}
POSITION = (768, 1280)
AXE_POWER = {"uses": 3, "intervalMs": {1: 6500, 3: 7000, 12: 7500, 21: 8000, 33: 8000}, "aura": STORM}
ASSETS = Path(__file__).resolve().parents[2] / ".tools/intl-inputs/190032019/assets"


def loadout(*items):
    hero = {"id": KING, "level": 1, "equipment": [{"id": name, "level": 1} for name in items]}
    army = {"format_version": 2, "units": [], "heroes": [hero], "sieges": [], "squads": [],
            "spells": [{"id": REVIVE_SPELL, "level": 1, "count": 2}]}
    gear = {name: {"nativeId": code, "power": power, "nativeLevels": {1: 1}} for name, code, power in (
        ("Axe", AXE, AXE_POWER), ("Boots", 90_000_008, {"uses": 1}), ("Passive", 90_000_040, {"uses": 0}))}
    groups = {"units": {}, "equipment": gear, "heroes": {KING: {"nativeId": KING_ID, "nativeLevels": {1: 1},
                                                  "defaultEquipment": ["Boots"]}},
              "spells": {REVIVE_SPELL: {"nativeLevels": {1: 1}}}}
    return army, SimpleNamespace(normalize=lambda value: value, groups=groups)


class HeroBattleTests(unittest.TestCase):
    @unittest.skipUnless((ASSETS / "logic/character_items.csv").is_file(), "19.32.18 tables")
    def test_equipment_uses_and_effect_plus_cooldown(self):
        powers = equipment_powers(ASSETS)
        self.assertEqual(powers[AXE]["aura"], STORM)
        self.assertEqual(powers[AXE]["uses"], 3)
        self.assertEqual(powers[90_000_008]["uses"], 1)
        self.assertEqual(powers[90_000_040]["uses"], 0)
        for level, interval in AXE_POWER["intervalMs"].items():
            self.assertEqual(powers[AXE]["intervalMs"][level], interval)

    def test_passives_and_shared_input(self):
        for names, expected in (((), 1), (("Passive",), 0), (("Boots", "Passive"), 1),
                                (("Boots", "Axe"), 3), (("Axe", "Boots"), 3)):
            army, lib = loadout(*names)
            self.assertEqual(hero_power(army["heroes"][0], lib.groups).uses, expected)
        army, lib = loadout("Axe")
        for level, ticks in ((1, 407), (3, 438), (12, 469), (21, 500), (33, 500)):
            army["heroes"][0]["equipment"][0]["level"] = level
            self.assertEqual(hero_power(army["heroes"][0], lib.groups).interval, ticks)

    def test_plan_sorts_then_checks_cooldown_and_charges(self):
        def plan(*seconds):
            army, library = loadout("Boots", "Axe")
            orders = [dict(DROP, count=1, second=1), *(dict(CAST, second=s) for s in seconds)]
            document = {"attacker": {}}
            compile_attack(document, {"objects": []}, army, orders, library)
            return [cmd["c"]["base"]["t"] for cmd in document["cmd"] if cmd["ct"] == HERO_ABILITY]

        self.assertEqual(plan(15, 1, 8), [63, 500, 938])
        for seconds in ((0,), (1, 7), (1, 8, 8), (1, 8, 15, 22)):
            with self.assertRaises(MessageError):
                plan(*seconds)

    def test_revive_requires_confirmed_friendly_death_and_uses_exact_coordinates(self):
        orders = LiveOrders(*loadout("Boots"))
        orders.consume("hero", KING, 0, POSITION)
        defender = [1, KING_ID, *POSITION, 100, 100]
        hero = [2, KING_ID, *POSITION, 65, 100]
        orders.observe_heroes([defender, hero], [[1, 1], [2, 0]], [], [])
        self.assertEqual(orders.hero_states(1)[KING]["hp"], 65)
        clone = [3, KING_ID, *POSITION, 99, 100]
        for exits in ([], [[2, 1, 1]], [[3, 2, 2]]):
            orders.observe_heroes([defender, clone], [[1, 1], [3, 0]], exits, [])
            with self.assertRaises(MessageError):
                orders.compile(REVIVE, 5)
        self.assertEqual(orders.hero_states(5)[KING]["state"], "recalled")
        orders.observe_heroes([hero], [[2, 0]], [], [])
        self.assertEqual(orders.hero_states(6)[KING]["state"], "ready")
        orders.observe_heroes([clone], [[3, 0]], [[9, 2, 1]], [], [[2, 897, 912]])
        self.assertEqual(orders.hero_states(9)[KING]["state"], "dead")
        for request in (dict(REVIVE, target_hero="Other"), dict(REVIVE, x=1, y=2), dict(REVIVE, target_hero=[])):
            with self.assertRaises(MessageError):
                orders.compile(request, 10)
        command, event = orders.compile(REVIVE, 10)
        self.assertEqual(command, {"ct": CAST_SPELL, "c": {"base": {"t": 10}, "d": REVIVE_SPELL, "x": 897, "y": 912}})
        self.assertEqual(event["x"], 897 / 512)
        orders.consume("spell", REVIVE_SPELL, 10, (897, 912), KING)
        self.assertTrue(orders.hero_states(11)[KING]["reviving"])
        self.assertFalse(orders.hero_states(11)[KING]["revivable"])
        self.assertFalse(orders.hero_states(135)[KING]["reviving"])
        with self.assertRaises(MessageError):
            orders.compile(REVIVE, 11)
        self.assertEqual(orders.remaining["spell", REVIVE_SPELL], 1)
        orders.observe_heroes([hero], [[2, 0]], [], [])
        self.assertEqual(orders.hero_states(83)[KING]["state"], "alive")
        self.assertFalse(orders.hero_states(83)[KING]["reviving"])
        orders.observe_heroes([], [], [[94, 2, 1]], [])
        self.assertTrue(orders.hero_states(94)[KING]["revivable"])

    def test_power_after_recall_waits_for_return_and_existing_cooldown(self):
        actor = [2, KING_ID, *POSITION, 20, 100]
        for returned in range(56, 60):
            for kit, used, ready in (("Boots", False, 64), ("Axe", False, 64), ("Axe", True, 410)):
                orders = LiveOrders(*loadout(kit))
                orders.consume("hero", KING, 0, POSITION)
                orders.observe_heroes([actor], [[2, 0]], [], [])
                if used:
                    orders.consume("hero_ability", KING, 3)
                orders.observe_heroes([], [], [[25, 2, 2]], [])
                orders.observe_heroes([actor], [[2, 0]], [], [], tick=returned + 1)
                self.assertEqual(orders.hero_states(ready - 1)[KING]["state"], "alive")
                with self.assertRaises(MessageError):
                    orders.compile(CAST, ready - 1)
                self.assertEqual(orders.hero_states(ready)[KING]["state"], "ready")
                self.assertEqual(orders.compile(CAST, ready)[0]["ct"], HERO_ABILITY)

    def test_automatic_storm_counted_once_and_survives_revival(self):
        orders = LiveOrders(*loadout("Axe", "Boots"))
        orders.consume("hero", KING, 0, POSITION)
        actor = [2, KING_ID, *POSITION, 20, 100]
        for tick in (10, 40, 82):
            orders.observe_heroes([actor], [[2, 0]], [], [[tick, [[300, STORM, 0, 0, 0, 0]]]])
        self.assertEqual(orders.hero_states(82)[KING]["uses"], 2)
        orders.observe_heroes([], [], [[98, 2, 1]], [])
        with self.assertRaises(MessageError):
            orders.compile(CAST, 500)
        orders.observe_heroes([actor], [[2, 0]], [], [])
        self.assertEqual(orders.hero_states(500)[KING]["state"], "ready")

    def test_repeats_only_play_the_multi_use_equipment(self):
        army, lib = loadout("Axe", "Boots")
        document = {"attacker": {}}
        LiveOrders(army, lib).populate(document["attacker"])
        catalogue = ({KING: KING_ID}, {}, {}, {AXE, 90_000_008})
        with patch("battle_signals.signal_catalogue", return_value=catalogue), \
                patch("battle_signals.equipment_powers", return_value={AXE: AXE_POWER}):
            signals = BattleSignals(document)
            for tick in (8, 415, 822, 1229):
                signals.add({"kind": "hero_ability", "sourceId": KING, "tick": tick}, {})
            self.assertEqual(signals.snapshot()["repeats"][KING_ID], [[415, [[AXE, 1]]], [822, [[AXE, 1]]]])

    def test_replay_automatic_power_then_two_manual_casts_after_revive(self):
        army, library = loadout("Boots", "Axe")
        document = {"attacker": {}, "cmd": [{}, {}, {}]}
        LiveOrders(army, library).populate(document["attacker"])
        catalogue = ({KING: KING_ID}, {}, {}, {AXE, 90_000_008})
        powers = {AXE: AXE_POWER, 90_000_008: {"uses": 1}}
        orders = [{"kind": "hero", "sourceId": KING, "tick": 0},
                  {"kind": "hero_ability", "sourceId": KING, "tick": 500},
                  {"kind": "hero_ability", "sourceId": KING, "tick": 910}]
        sample = [12, KING_ID, *POSITION, 50, 100]
        ticks = (0, 8, 16, 24, 32, 480, 504, 912)
        replay = {
            "actorFrames": [[t, [sample] if t not in (0, 24) else []] for t in ticks],
            "actorVisualFrames": [[t, [[12, 0, 1, 0, 0, 0, 0]] if t not in (0, 24) else []] for t in ticks],
            "actorExits": [[20, 12, 1]],
            "spellFrames": [[t, [[i, STORM, *POSITION, 4096, 0]]] for i, t in ((1, 9), (1, 13), (2, 501), (3, 911))],
        }
        with patch("battle_signals.signal_catalogue", return_value=catalogue), \
                patch("battle_signals.equipment_powers", return_value=powers), \
                patch("hero_state.equipment_powers", return_value=powers):
            cards = BattleSignals(document)
            frames = dict(replay_hero_frames(cards, orders, replay)[KING])
            events = replay_signals(document, orders, cards)
        self.assertEqual([frames[t]["uses"] for t in (16, 24, 32, 504, 912)], [2, 2, 2, 1, 0])
        self.assertEqual([frames[t]["state"] for t in (24, 32, 480)], ["dead", "alive", "ready"])
        self.assertEqual(events["powers"][KING_ID], [8, [[90_000_008, 1], [AXE, 1]]])
        self.assertEqual(events["repeats"][KING_ID], [[500, [[AXE, 1]]], [910, [[AXE, 1]]]])

    def test_saved_command_without_a_storm_spends_no_charge_when_effects_are_available(self):
        army, library = loadout("Axe")
        document = {"attacker": {}}
        LiveOrders(army, library).populate(document["attacker"])
        orders = [{"kind": "hero", "sourceId": KING, "tick": 0},
                  {"kind": "hero_ability", "sourceId": KING, "tick": 2}]
        sample = [12, KING_ID, *POSITION, 50, 100]
        replay = {"actorFrames": [[8, [sample]]], "actorVisualFrames": [[8, [[12, 0]]]]}
        with patch("battle_signals.signal_catalogue", return_value=({KING: KING_ID}, {}, {}, {AXE})), \
                patch("hero_state.equipment_powers", return_value={AXE: AXE_POWER}):
            for effects, expected in (({}, 2), ({"spellFrames": []}, 3)):
                signals = BattleSignals(document)
                card = replay_hero_frames(signals, orders, replay | effects)[KING][0][1]
                self.assertEqual(card["uses"], expected)
                self.assertEqual(KING_ID in signals.powers, expected == 2)

    def test_card_observations_do_not_turn_hidden_replay_layers_back_on(self):
        signals = SimpleNamespace(gear={KING_ID: [[AXE, 1]]})
        pool = SimpleNamespace(spell_frames_available=True)
        for actors in (False, True):
            view = ReplayView(frozenset({"actors"} if actors else {"health"}), "timeline", synchronized=actors)
            with patch("hero_state.equipment_powers", return_value={AXE: AXE_POWER}):
                capture = card_capture(view, signals, pool)
            self.assertTrue(capture.spells and capture.actor_health)
            response = {"actorFrames": [[1, [[12, KING_ID, *POSITION, 50, 100]]]],
                        "actorVisualFrames": [], "spellFrames": [], "actorExits": [],
                        "visualization": {"actorSampleCount": 1, "layers": sorted(capture.layers)}}
            keep_display_layers(view, response)
            self.assertEqual(set(response["visualization"]["layers"]), view.layers)
            self.assertNotIn("spellFrames", response)
            if actors:
                self.assertEqual(response["actorFrames"][0][1][0], [12, KING_ID, *POSITION])
            else:
                self.assertEqual(response, {"visualization": {"layers": ["health"]}})

    def test_first_tick_movement_confirmed_only_by_new_friendly_actor(self):
        class MovingHero(Pool):
            accepts = False  # The older receipt requires exact deployment coordinates.
            actor_visuals_available = True
            friendly = False

            def live_step(self, tick, commands=(), **kwargs):
                result = super().live_step(tick, commands, **kwargs)
                if commands:
                    result["actorFrame"][1].append([1, KING_ID, 745, 1285, 80, 100])
                    result["actorVisualFrame"][1].append([1, int(not self.friendly), 1, -1, -1, -1, 0])
                return result

        clock, engine = Clock(), MovingHero()
        battle = LiveBattle(engine, {"cmd": [], "end_tick": 11250}, {}, LiveOrders(*loadout("Boots")), clock)
        self.addCleanup(battle.close)
        with patch("live_battle.sleep", clock.advance):
            rejected = battle.step({"action": DROP})
            self.assertEqual(rejected["status"], "preparing")
            self.assertNotIn("heroStates", rejected)
            engine.friendly = True
            state = battle.step({"action": DROP})
        self.assertEqual(state["events"][-1]["status"], "applied")
        self.assertEqual(state["heroStates"][KING]["hp"], 80)
        self.assertEqual(battle.orders.heroes[KING].position, (745, 1285))
        self.assertEqual(battle.document["cmd"][0]["c"]["x"], POSITION[0])

    def test_hidden_effects_still_confirm_subsequent_activations(self):
        class Engine(Pool):
            actor_visuals_available = spell_frames_available = True
            deployed = False
            storms = 0

            def live_step(self, tick, commands=(), *, spells=False, **kwargs):
                result = super().live_step(tick, commands, **kwargs)
                zones = []
                if commands:
                    if commands[0]["ct"] == HERO_ABILITY:
                        result["commandApplied"] = [None if self.storms else True]
                        self.storms += 1
                        zones.append([self.storms, STORM, 768, 1280, 4096, 0])
                    else:
                        self.deployed = True
                if self.deployed:
                    result["actorFrame"][1].append([1, KING_ID, *POSITION, 100, 100])
                    result["actorVisualFrame"][1].append([1, 0, 1, -1, -1, -1, 0])
                if spells:
                    result["spellFrames"] = [[tick, zones]]
                return result

        clock, engine = Clock(), Engine()
        battle = LiveBattle(engine, {"cmd": [], "end_tick": 11250}, {}, LiveOrders(*loadout("Axe")), clock)
        self.addCleanup(battle.close)
        with patch("live_battle.sleep", clock.advance):
            battle.step({"action": DROP})
            for remaining in (2, 1, 0):
                state = battle.step({"action": CAST})
                self.assertNotIn("spellFrames", state)
                self.assertNotIn("actorVisuals", state)
                self.assertEqual(state["events"][-1]["status"], "applied")
                self.assertEqual(state["heroStates"][KING]["uses"], remaining)
                self.assertEqual(state["heroStates"][KING]["state"], "alive")
                with self.assertRaises(MessageError):
                    battle.step({"action": CAST})
                clock.advance(6.52)
            with self.assertRaises(MessageError):
                battle.step({"action": CAST})
        self.assertEqual(len(battle.document["cmd"]), 4)
