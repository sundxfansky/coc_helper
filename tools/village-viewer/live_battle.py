"""Drive a leased native replay context from a wall clock and record its input."""

import logging
from collections import Counter, deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
from functools import partial
from math import ceil
from secrets import token_urlsafe
from sys import float_info
from threading import Event, Lock, Thread
from time import monotonic, sleep

from armies import MAX_UNITS, read_army
from attack_plan import (ACTIVATIONS, CASTLE_DATA, DEPLOYMENTS, REVIVE_SPELL, TICK_MS, TILE_UNITS,
                         battle_army, castle_troops, hero_power, native_order, populate_attacker, recall_source)
from hero_state import DeployedHero
from local_replay import ReplayUnavailable, full_snapshots
from localization import MessageError
from replay_view import checked_actors, checked_actor_visuals, checked_defense_frames, checked_exits
from battle_signals import BattleSignals


UPDATE_SECONDS = .08
PREPARATION_SECONDS = 30
MIN_LIVE_SPEED = .25
CASTLE_SPAWN_TICKS = 8
ACTIVE_IDLE_SECONDS = 60
PAUSED_IDLE_SECONDS = 300
ACTIVE_STATES = ("preparing", "running", "paused")
QUEUE_IDLE_SECONDS = 20
MAX_WAITING = 16
RECORDING_SECONDS = 3600
MAX_RECORDINGS = 16
# Same strict client thresholds as the human gestures used by the RL environment.
HOLD_DELAY_TICKS = 400 // TICK_MS + 1
HOLD_REPEAT_TICKS = 120 // TICK_MS + 1
HOLD_IDLE_SECONDS = .6
SCORE_KEYS = ("stars", "destruction", "finalTick", "scoreFinalized", "contextFinished", "simulationMicroseconds")


def live_speed(value):
    if type(value) not in (int, float) or not MIN_LIVE_SPEED <= value <= float_info.max:
        raise MessageError("live_invalid_speed")
    return float(value)


class LiveOrders:
    def __init__(self, composition, library, siege_id=None, *, equipment_town_hall=None, castle=False, squads=False,
                 warden=None):
        """``castle`` adds the Clan Castle card when the army has castle troops its siege machine does not carry
        (``attack_plan.castle_troops``); ``squads`` adds one troop card per Squad. Both are off by default.
        ``warden`` sets the Grand Warden to "ground" or "air"; None follows the army."""
        self.equipment_town_hall = equipment_town_hall
        self.castle, self.squads, self.warden = castle, squads, warden
        self.library = library if isinstance(composition, dict) and composition.get("format_version") == 2 else None
        self.siege = None
        self.heroes = {}
        if self.library:
            self.army = library.normalize(composition)
            if castle:
                self.army = battle_army(self.army)
            sieges = self.army["sieges"]
            if siege_id is None:
                self.siege = next(iter(sieges), None)
            else:
                self.siege = next((row for row in sieges if row["id"] == siege_id), None)
            self.inventory = {(kind, row["id"]): row for kind, (group, _) in DEPLOYMENTS.items()
                              for row in (self.army[group] + self.army["squads"] if squads and kind == "troop" else self.army[group])
                              if kind != "siege" or row is self.siege}
            if castle and castle_troops(self.army, self.siege):
                self.inventory["castle", CASTLE_DATA] = {"level": 1, "count": 1}
        else:
            self.inventory = {("troop", source): {"level": level, "count": count}
                              for source, (level, count) in read_army(composition).items()}
        if siege_id is not None and (type(siege_id) is not int or self.siege is None):
            raise MessageError("one_siege_per_battle")
        if not self.inventory:
            raise MessageError("unsupported_attack_order")
        self.remaining = Counter({key: 1 if key[0] in ("siege", "castle") else row.get("count", 1)
                                  for key, row in self.inventory.items()})

    def populate(self, avatar, *, army_town_hall=None):
        if self.library:
            if self.equipment_town_hall is None:
                self.equipment_town_hall = army_town_hall
            populate_attacker(avatar, self.army, self.library, self.siege, army_town_hall=army_town_hall,
                              equipment_town_hall=self.equipment_town_hall, castle=self.castle, squads=self.squads,
                              warden=self.warden)
            return
        avatar["units"] = [{"id": source, "cnt": entry["count"]} for (_, source), entry in self.inventory.items()]
        avatar["unit_upgrades"] = [{"id": source, "cnt": entry["level"] - 1}
                                   for (_, source), entry in self.inventory.items()]

    def compile(self, action, tick):
        if not isinstance(action, dict):
            raise MessageError("order_values")
        kind, source = action.get("kind"), action.get("source_id")
        if type(kind) is not str or type(source) not in (int, str):
            raise MessageError("order_values")
        unit_kind = ACTIVATIONS[kind][0] if kind in ACTIVATIONS else kind
        key = (unit_kind, source)
        if not self.remaining[kind, source]:
            raise MessageError("order_army_limit", id=source)
        if "target_hero" in action:
            target = action["target_hero"]
            hero = self.heroes.get(target) if type(target) is str else None
            if (kind != "spell" or source != REVIVE_SPELL or not hero or not hero.can_revive(tick)
                    or "x" in action or "y" in action):
                raise MessageError("live_revive_unavailable")
            return native_order(kind, source, tick, self.inventory[key], self.library, position=hero.position)
        if kind == "hero_ability":
            hero = self.heroes[source]
            if hero.exit_reason:
                raise MessageError("invalid_hero_activation")
            if tick < hero.ready_at:
                raise MessageError("hero_ability_cooldown")
        x = y = None
        if kind in DEPLOYMENTS or kind == "castle":
            x, y = action.get("x"), action.get("y")
            if any(type(value) is not int or not 0 <= value < 50 for value in (x, y)):
                raise MessageError("order_values")
        return native_order(kind, source, tick, self.inventory[key], self.library, x, y)

    def consume(self, kind, source, tick=0, position=None, target_hero=None, *, actor=None):
        self.remaining[kind, source] -= 1
        # Deploy the garrison either directly or by siege, never twice.
        if kind == "castle" and self.siege:
            self.remaining["siege", self.siege["id"]] = 0
        elif kind == "siege" and ("castle", CASTLE_DATA) in self.inventory:
            self.remaining["castle", CASTLE_DATA] = 0
        if kind == "hero":
            groups = self.library.groups
            power = hero_power(self.inventory[kind, source], groups, self.equipment_town_hall)
            self.heroes[source] = DeployedHero(groups["heroes"][source]["nativeId"], power, actor=actor, position=position)
            self.remaining["hero_ability", source] = power.uses
        elif kind == "hero_ability":
            self.heroes[source].activate(tick)
        elif kind == "spell" and source == REVIVE_SPELL and position is not None:
            # A normal map cast also targets the closest fallen hero within
            # eight tiles. Lock that card until the delayed projectile arrives.
            def distance(hero):
                return sum((a - b) ** 2 for a, b in zip(position, hero.position))
            targets = (hero for hero in self.heroes.values() if hero.can_revive(tick))
            nearest = self.heroes.get(target_hero) or min(targets, key=distance, default=None)
            if nearest and distance(nearest) <= (8 * TILE_UNITS) ** 2:
                nearest.reviving_until = tick + 2000 // TICK_MS
        elif kind == "siege":
            self.remaining["siege_release", source] = 1

    def observe_heroes(self, actors, visuals, exits, spells, fallen=(), signals=None, *, tick=None):
        teams = {row[0]: row[1] for row in visuals}
        reasons = {serial: reason for _, serial, reason in exits}
        positions = {serial: (x, y) for serial, x, y in fallen}
        for source, hero in self.heroes.items():
            hero.observe(actors, teams, reasons, positions, tick=tick)
            automatic = hero.observe_power(spells)
            if automatic is not None and signals:
                signals.activate(hero.native_id, automatic)
            self.remaining["hero_ability", source] = hero.uses

    def hero_states(self, tick):
        return {source: {**hero.snapshot(tick), "reviving": tick < hero.reviving_until}
                for source, hero in self.heroes.items()}

    def available(self):
        return [{"kind": kind, "source_id": source, "count": count}
                for (kind, source), count in self.remaining.items()]


@dataclass
class HeldDeployment:
    action: dict
    next_tick: int
    expires: float


class LiveBattle:
    def __init__(self, pool, document, placed, orders, clock, projectiles=False, spells=False, defenses=False, speed=1,
                 actor_visuals=False, *, identity=None, owner=None):
        self.id = identity or token_urlsafe(18)
        self.owner = owner
        self.lock = Lock()
        self.clock = clock
        self.document = document
        self.end_tick = document["end_tick"]
        self.placed, self.orders = placed, orders
        self.events = []
        self.preparation_events = deque(maxlen=6)
        self.milestones = []
        self.town_hall = next((identity for identity, data_id, _ in placed.values() if data_id == 1_000_001), None)
        self.town_hall_destroyed = False
        self.actors = []
        can_view = getattr(pool, "actor_visuals_available", False)
        self.actor_visuals = actor_visuals and can_view
        self.track_heroes = can_view and any(kind == "hero" for kind, _ in orders.inventory)
        self.exits = None
        self.signals = BattleSignals(document) if self.actor_visuals or defenses else None
        self.visual_rows = []
        self.can_observe_projectiles = getattr(pool, "projectile_frames_available", False)
        self.projectiles = projectiles and self.can_observe_projectiles
        self.projectile_frames = deque(maxlen=16)
        self.beam_frames = deque(maxlen=16)
        self.can_observe_spells = getattr(pool, "spell_frames_available", False)
        self.spells = spells and self.can_observe_spells
        self.spell_frames = deque(maxlen=24)
        self.can_observe_defenses = getattr(pool, "defense_frames_available", False)
        self.defenses = defenses and self.can_observe_defenses
        self.defense_states = []
        self.can_recall = getattr(pool, "recall_available", False)
        self.recalled_groups = {}
        self.score = {"stars": 0, "destruction": 0}
        self.tick = 0
        self.elapsed = 0.
        self.speed = live_speed(speed)
        self.status = "preparing"
        self.held = None
        self.finished_at = None
        self.lease = pool.session(document)
        self.session = self.lease.__enter__()
        try:
            self.observe(self.step_native(0))
        except BaseException:
            self.close()
            raise
        self.since = self.last_contact = clock()
        self.prepares_until = self.since + PREPARATION_SECONDS

    def observe(self, native):
        self.tick = native["finalTick"]
        for stars in range(self.score["stars"] + 1, native["stars"] + 1):
            self.milestones.append({"tick": self.tick, "kind": "star", "value": stars})
        for threshold in (25, 50, 75, 100):
            if self.score["destruction"] < threshold <= native["destruction"]:
                self.milestones.append({"tick": self.tick, "kind": "damage_milestone", "value": threshold})
        self.score = {key: native[key] for key in SCORE_KEYS}
        if "frame" in native:
            _, health = next(full_snapshots({"frames": [native["frame"]]}, [self.tick], self.placed))
            destroyed = [[identity, True] for identity, hp, maximum in health if hp == 0 and maximum > 0]
            if not self.town_hall_destroyed and [self.town_hall, True] in destroyed:
                self.milestones.append({"tick": self.tick, "kind": "town_hall_destroyed"})
                self.town_hall_destroyed = True
            self.frame = {"tick": self.tick, "health": health, "destroyed": destroyed}
        if "actorFrame" in native:
            (_, self.actors), = checked_actors([native["actorFrame"]], [self.tick], True)
            exits = ()
            if self.actor_visuals or self.track_heroes:
                (_, self.visual_rows), = checked_actor_visuals([native.get("actorVisualFrame")], [native["actorFrame"]])
                if "actorExits" in native:
                    exits = checked_exits(native["actorExits"], self.tick)
                    if self.exits is None:
                        self.exits = deque(maxlen=256)
                    self.exits.extend(exits)
                    while self.exits and self.tick - self.exits[0][0] > 64:
                        self.exits.popleft()
            if self.orders.heroes:
                self.orders.observe_heroes(self.actors, self.visual_rows, exits, native.get("spellFrames", ()),
                                           native.get("fallenHeroes", ()), self.signals, tick=self.tick)
        if self.projectiles:
            self.projectile_frames.extend(native.get("projectileFrames", ()))
            self.beam_frames.extend(native.get("beamFrames", ()))
        if self.spells:
            self.spell_frames.extend(native.get("spellFrames", ()))
        if self.defenses and (frames := checked_defense_frames(native.get("defenseFrames", []), self.tick)):
            self.defense_states = frames[-1][1]
        if "recalledGroups" in native:
            self.recalled_groups = {
                recall_source(group["index"], group["donated"]): group for group in native["recalledGroups"]
            }

    def step_native(self, target, commands=(), **observations):
        if (self.actor_visuals or self.track_heroes) and observations.get("actors", True):
            observations["actor_visuals"] = True
        if self.projectiles:
            observations["projectiles"] = True
        if self.spells or (self.can_observe_spells and any(h.power.aura for h in self.orders.heroes.values())):
            observations["spells"] = True
        if self.defenses:
            observations["defenses"] = True
        if self.can_recall:
            observations["recalls"] = True
        return self.session.live_step(target, commands, **observations)

    def advance(self, now):
        if self.status == "preparing" and now >= self.prepares_until:
            self.since = self.prepares_until
            self.status = "running"
        if self.status != "running":
            return
        target = int(min(self.end_tick, self.elapsed_at(now) * 1000 / TICK_MS))
        if self.held and now >= self.held.expires:
            self.held = None
        self.advance_held(target, now)
        if self.status != "running":
            return
        if target > self.tick:
            self.observe(self.step_native(target, buildings=target - self.frame["tick"] >= 12 or target == self.end_tick))
        if self.tick >= self.end_tick or self.score["contextFinished"]:
            self.finish(now)

    def advance_held(self, target, now):
        while (held := self.held) and held.next_tick < target:
            if held.next_tick > self.tick:
                self.observe(self.step_native(held.next_tick, buildings=False, actors=False))
            if self.score["contextFinished"]:
                self.finish(now)
                return
            if not self.command(held.action, now):
                self.held = None
                return
            if (not self.orders.remaining["troop", held.action["source_id"]]
                    or len(self.document["cmd"]) >= MAX_UNITS):
                self.held = None
                return
            held.next_tick += HOLD_REPEAT_TICKS

    def update_hold(self, request, now):
        x, y = request["x"], request["y"]
        if "source_id" not in request:
            if self.held:
                self.held.action.update(x=x, y=y)
                self.held.expires = now + HOLD_IDLE_SECONDS
            return
        source = request["source_id"]
        action = {"kind": "troop", "source_id": source, "x": x, "y": y}
        if (self.command(action, now) and self.status == "running"
                and self.orders.remaining["troop", source] and len(self.document["cmd"]) < MAX_UNITS):
            self.held = HeldDeployment(action, self.tick - 1 + HOLD_DELAY_TICKS, now + HOLD_IDLE_SECONDS)

    def elapsed_at(self, now):
        return self.elapsed + (now - self.since) * self.speed

    def change_speed(self, speed, now):
        if self.status == "running":
            self.elapsed = self.elapsed_at(now)
            self.since = now
        self.speed = speed

    def castle_spawned(self, native):
        # The bridge has no inventory receipt for a castle drop. Check for a
        # newly spawned member of this garrison, excluding pre-existing actors.
        previous = {row[0] for row in self.actors}
        troops = {row["id"] for row in self.document["attacker"]["alliance_units"]}
        actors = native["actorFrame"][1]
        visuals = native.get("actorVisualFrame")
        return any(row[0] not in previous and row[1] in troops and (not visuals or visuals[1][i][1] == 0)
                   for i, row in enumerate(actors))

    def command(self, action, now):
        preparing = self.status == "preparing"
        if not preparing and self.status != "running":
            raise MessageError("live_not_running")
        if len(self.document["cmd"]) >= MAX_UNITS:
            raise MessageError("troop_count_limit", max_units=MAX_UNITS)
        recall = isinstance(action, dict) and action.get("kind") == "recall"
        if recall:
            source, x, y = (action.get(key) for key in ("source_id", "x", "y"))
            if type(source) is not str or any(type(value) is not int or not 0 <= value < 50 for value in (x, y)):
                raise MessageError("order_values")
            group = self.recalled_groups.get(source)
            if not group or not group["ready"]:
                raise MessageError("live_recall_unavailable")
            command, event = native_order("recall", source, self.tick, group, None, x, y)
        else:
            command, event = self.orders.compile(action, self.tick)
        # A command at tick N is consumed while the engine advances to N + 1.
        # Wait for that boundary so repeated requests cannot speed up the clock.
        since = now if preparing else self.since
        next_time = since + ((self.tick + 1) * TICK_MS / 1000 - self.elapsed) / self.speed
        delay = next_time - self.clock()
        if delay > 0:
            sleep(delay)
        native = self.step_native(self.tick + 1, [command])
        applied, = native.get("commandApplied", [None])
        deployed_actor = None
        if event["kind"] == "hero" and self.track_heroes:
            # The Warden and Royal Champion can move in the deployment tick.
            # Older bridge receipts check for an exact match at the original
            # coordinates. A new friendly serial also confirms the placement.
            old = {row[0] for row in self.actors}
            friendly = {row[0] for row in native["actorVisualFrame"][1] if row[1] == 0}
            added = [row[0] for row in native["actorFrame"][1]
                     if row[1] == command["c"]["d"] and row[0] not in old and row[0] in friendly]
            if len(added) == 1:
                deployed_actor, = added
                applied = True
        if event["kind"] == "hero_ability" and applied is None:
            hero = self.orders.heroes[event["sourceId"]]
            # Some equipment has a wind-up. Only a multi-use, instant aura
            # (Blizzard Axe) should be rejected for no effect in this tick.
            if hero.new_aura(native.get("spellFrames", ())):
                applied = True
            elif hero.power.uses > 1 and hero.power.aura and "spellFrames" in native:
                applied = False
        if event["kind"] == "castle" and applied is None:
            # The portal appears before the first passenger. Allow that first
            # spawn to arrive on the battle clock before resetting a first drop.
            target = min(self.tick + CASTLE_SPAWN_TICKS, self.end_tick)
            if not self.castle_spawned(native) and not native["contextFinished"] and target > native["finalTick"]:
                due = since + (target * TICK_MS / 1000 - self.elapsed) / self.speed
                sleep(max(0, due - self.clock()))
                native = self.step_native(target)
            applied = self.castle_spawned(native)
        status = "queued" if applied is None else "applied" if applied else "rejected"
        receipt = {**event, "source_id": event["sourceId"], "status": status}
        if preparing and applied is not True:
            # The replay engine validates placement while consuming its tick. Restore
            # the untouched start state when that click has no confirmed deployment.
            self.session.reset()
            if applied is None:
                receipt["status"] = "unconfirmed"
            self.preparation_events.append({**receipt, "phase": "preparation"})
            # Re-observe the reset context with the same visual fields as at
            # launch. A plain live_step omits actorVisualFrame and would close
            # an animated session after a rejected first placement.
            self.projectile_frames.clear()
            self.beam_frames.clear()
            self.spell_frames.clear()
            self.observe(self.step_native(0))
            self.advance(self.clock())
            return False
        if preparing:
            self.since = since
            self.status = "running"
        self.document["cmd"].append(command)
        if not recall and applied is not False:
            payload = command["c"]
            position = (payload["x"], payload["y"]) if "x" in payload else None
            self.orders.consume(event["kind"], event["sourceId"], self.tick, position, action.get("target_hero"),
                                actor=deployed_actor)
        self.events.append(receipt)
        if self.signals:
            self.signals.add(receipt, command)
        self.observe(native)
        if self.tick >= self.end_tick or self.score["contextFinished"]:
            self.finish(self.clock())
        return applied is True

    def step(self, request):
        with self.lock:
            now = self.clock()
            if self.status == "closed":
                raise MessageError("live_missing")
            self.last_contact = now
            if not isinstance(request, dict) or set(request) not in (
                    set(), {"action"}, {"hold"}, {"control"}, {"projectiles"}, {"spells"}, {"defenses"}, {"speed"}):
                raise MessageError("order_values")
            speed = live_speed(request["speed"]) if "speed" in request else None
            hold = request.get("hold")
            if hold is not None and (not isinstance(hold, dict) or set(hold) not in ({"x", "y"}, {"x", "y", "source_id"})
                    or any(type(hold[key]) is not int or not 0 <= hold[key] < 50 for key in ("x", "y"))
                    or ("source_id" in hold and type(hold["source_id"]) is not int)):
                raise MessageError("order_values")
            for layer in ("projectiles", "spells", "defenses"):
                if layer in request and type(request[layer]) is not bool:
                    raise MessageError("invalid_replay_visualization")
            if "control" in request and request["control"] not in ("pause", "resume", "finish", "close"):
                raise MessageError("order_values")
            control = request.get("control")
            if ("hold" in request and (hold is None or "source_id" in hold)
                    or "action" in request or control in ("pause", "finish", "close")):
                self.held = None
            if control == "close" and self.status != "finished":
                self.close()
                return {"id": self.id, "status": "closed"}
            try:
                if "projectiles" in request and self.status != "finished":
                    self.projectiles = request["projectiles"] and self.can_observe_projectiles
                    self.projectile_frames.clear()
                    self.beam_frames.clear()
                if "spells" in request and self.status != "finished":
                    self.spells = request["spells"] and self.can_observe_spells
                    self.spell_frames.clear()
                if "defenses" in request and self.status != "finished":
                    self.defenses = request["defenses"] and self.can_observe_defenses
                    if self.defenses:
                        self.observe(self.step_native(self.tick, buildings=False, actors=False))
                    else:
                        self.defense_states = []
                if request or (self.status == "preparing" and now >= self.prepares_until):
                    self.advance(now)
                if "action" in request:
                    self.command(request["action"], now)
                elif hold is not None:
                    self.update_hold(hold, now)
                elif control == "pause" and self.status == "running":
                    self.elapsed = self.elapsed_at(now)
                    self.status = "paused"
                elif control == "resume" and self.status == "paused":
                    self.since = now
                    self.status = "running"
                elif control == "finish" and self.status != "finished":
                    self.finish(now)
                elif speed is not None and self.status != "finished":
                    self.change_speed(speed, now)
            except MessageError:
                raise
            except Exception:
                self.close()
                raise
            return self.snapshot()

    def snapshot(self):
        prep_ms = max(0, ceil((self.prepares_until - self.clock()) * 1000)) if self.status == "preparing" else 0
        recent_events = self.events[-20:]
        if len(recent_events) < 20:
            recent_events = [*self.preparation_events, *recent_events][-20:]
        result = {"id": self.id, "tick": self.tick, "endTick": self.end_tick, "tickMs": TICK_MS,
                "preparationRemainingMs": prep_ms, "speed": self.speed,
                "status": self.status, "result": self.score, "frame": self.frame, "actors": self.actors,
                "remaining": self.orders.available(), "events": recent_events, "milestones": self.milestones.copy(),
                "recordingAvailable": self.status == "finished", "holding": self.held is not None}
        if self.orders.heroes:
            result["heroStates"] = self.orders.hero_states(self.tick)
        if self.actor_visuals:
            result["actorVisuals"] = self.visual_rows
            if self.exits is not None:
                result["actorExits"] = list(self.exits)
        if self.signals:
            result["motionEvents"] = self.signals.snapshot()
        if self.can_recall:
            result["recalledGroups"] = [{"source_id": key, "count": group["count"], "ready": group["ready"]}
                                        for key, group in self.recalled_groups.items()]
        if self.projectiles:
            result["projectileFrames"] = list(self.projectile_frames)
            result["beamFrames"] = list(self.beam_frames)
        if self.spells:
            result["spellFrames"] = list(self.spell_frames)
        if self.defenses:
            result["defenseStates"] = self.defense_states
        return result

    def finish(self, now):
        self.held = None
        if self.frame["tick"] != self.tick:
            self.observe(self.session.live_step(self.tick, actors=False, actor_health=False))
        self.document["end_tick"] = self.tick
        self.release()
        self.finished_at = now
        self.status = "finished"

    def recording(self):
        with self.lock:
            if self.status != "finished":
                raise MessageError("live_recording_pending")
            return deepcopy(self.document), list(self.events), self.placed, self.score

    def release(self):
        if self.session is not None:
            self.session = None
            self.lease.__exit__(None, None, None)

    def close(self):
        self.held = None
        self.status = "closed"
        self.release()


@dataclass
class Ticket:
    owner: str | None
    create: Callable[[], LiveBattle]
    last_contact: float
    cancelled: bool = False


class LiveBattles:
    """Reserve one slot per guest. Only the head of the queue may claim a free slot."""

    def __init__(self, clock=monotonic, *, slots=1):
        self.clock = clock
        self.slots = slots
        self.lock = Lock()
        self.battles = {}
        self.waiting = {}  # Insertion order is the arrival order of validated requests.
        self.opening = {}
        self.stopped = Event()
        self.thread = None

    def _active(self):
        return [b for b in self.battles.values() if b.status in ACTIVE_STATES]

    def counts(self):
        with self.lock:
            active = len(self.opening) + len(self._active())
            return {"liveBusy": bool(active or self.waiting), "liveSlots": self.slots,
                    "liveActive": active, "liveWaiting": len(self.waiting)}

    def busy(self):
        return self.counts()["liveBusy"]

    def _expire_waiters(self):
        now = self.clock()
        for identity, ticket in list(self.waiting.items()):
            if now - ticket.last_contact > QUEUE_IDLE_SECONDS:
                del self.waiting[identity]

    def _queued(self, identity):
        return {"id": identity, "status": "queued", "position": list(self.waiting).index(identity) + 1}

    def start(self, pool, document, placed, orders, *, projectiles=False, spells=False, defenses=False, speed=1,
              actor_visuals=False, owner=None):
        identity = token_urlsafe(18)
        create = partial(LiveBattle, pool, document, placed, orders, self.clock, projectiles, spells, defenses, speed,
                         actor_visuals=actor_visuals, identity=identity, owner=owner)
        with self.lock:
            if self.stopped.is_set() or not getattr(pool, "live_available", False):
                raise ReplayUnavailable("live_unavailable")
            self._expire_waiters()
            active = self._active()
            if (any(b.owner == owner for b in active) or any(t.owner == owner for t in self.opening.values())
                    or any(t.owner == owner for t in self.waiting.values())):
                raise MessageError("live_guest_busy" if owner is not None else "live_busy")
            ticket = Ticket(owner, create, self.clock())
            if self.waiting or len(active) + len(self.opening) >= self.slots:
                if owner is None:
                    raise MessageError("live_busy")
                if len(self.waiting) >= MAX_WAITING:
                    raise MessageError("live_queue_full")
                self.waiting[identity] = ticket
                return self._queued(identity)
            self.opening[identity] = ticket
            if self.thread is None:
                self.thread = Thread(target=self.drive, name="live-battle-clock", daemon=True)
                self.thread.start()
        return self._open(identity, ticket)

    def _open(self, identity, ticket):
        # Acquiring a native worker can block. Never hold the dispatch lock during I/O.
        battle = None
        try:
            battle = ticket.create()
            initial = battle.snapshot()
            with self.lock:
                if ticket.cancelled or self.stopped.is_set():
                    raise MessageError("live_missing")
                self.battles[identity] = battle
                del self.opening[identity]
            return initial
        except BaseException:
            with self.lock:
                self.opening.pop(identity, None)
            if battle is not None:
                battle.close()
            raise

    def step(self, identity, request, owner=None):
        with self.lock:
            self._expire_waiters()
            ticket = self.waiting.get(identity) or self.opening.get(identity)
            if ticket is not None:
                if ticket.owner != owner or ticket.cancelled:
                    raise MessageError("live_missing")
                if request == {"control": "close"}:
                    self.waiting.pop(identity, None)
                    ticket.cancelled = True
                    return {"id": identity, "status": "closed"}
                if request != {}:
                    raise MessageError("order_values")
                if identity in self.opening:
                    return {"id": identity, "status": "queued", "position": 1}
                ticket.last_contact = self.clock()
                if next(iter(self.waiting)) != identity or len(self._active()) + len(self.opening) >= self.slots:
                    return self._queued(identity)
                self.opening[identity] = self.waiting.pop(identity)
        if ticket is not None:
            return self._open(identity, ticket)
        return self.get(identity, owner).step(request)

    def get(self, identity, owner=None):
        with self.lock:
            battle = self.battles.get(identity)
        if battle is None or battle.owner != owner or battle.status == "closed":
            raise MessageError("live_missing")
        return battle

    def drive(self):
        # A slow native step in one village must not freeze the other battle clocks.
        pending = {}
        with ThreadPoolExecutor(max_workers=self.slots, thread_name_prefix="live-clock") as clocks:
            while not self.stopped.wait(UPDATE_SECONDS):
                pending = {key: task for key, task in pending.items() if not task.done()}
                for battle in self.sweep():
                    if battle.id not in pending:
                        pending[battle.id] = clocks.submit(self.advance, battle)

    def sweep(self):
        with self.lock:
            self._expire_waiters()
            now = self.clock()
            kept = 0
            for battle in reversed(list(self.battles.values())):
                if battle.status == "finished":
                    kept += 1
                    if kept > MAX_RECORDINGS or now - battle.finished_at > RECORDING_SECONDS:
                        del self.battles[battle.id]
                elif battle.status == "closed":
                    del self.battles[battle.id]
            return self._active()

    def advance(self, battle):
        with battle.lock:
            if battle.status not in ACTIVE_STATES:
                return
            now = self.clock()
            lifetime = PAUSED_IDLE_SECONDS if battle.status == "paused" else ACTIVE_IDLE_SECONDS
            if now - battle.last_contact > lifetime:
                battle.close()
                return
            try:
                battle.advance(now)
            except Exception:
                logging.exception("The resident interactive session failed")
                battle.close()

    def close(self):
        self.stopped.set()
        with self.lock:
            battles = list(self.battles.values())
            self.battles.clear()
            self.waiting.clear()
        for battle in battles:
            with battle.lock:
                battle.close()
        if self.thread is not None:
            self.thread.join()
