"""Join friendly hero portraits to native actors for live battles and scrubbing."""

from dataclasses import dataclass, field, replace

from attack_plan import HeroPower, TILE_UNITS, equipment_power
from battle_catalogue import equipment_powers


@dataclass
class DeployedHero:
    native_id: int
    power: HeroPower
    uses: int = field(init=False)
    actor: int | None = None
    position: tuple | None = None
    hp: int = -1
    maximum: int = -1
    exit_reason: int = 0
    ready_at: int = 0
    reviving_until: int = 0
    last_aura: int | None = None

    def __post_init__(self):
        self.uses = self.power.uses

    def activate(self, tick):
        if self.uses and tick >= self.ready_at:
            self.uses -= 1
            self.ready_at = tick + self.power.interval
            return True
        return False

    def observe(self, actors, teams, exits, fallen, *, tick=None):
        # Lock onto the actor created by the deployment. Defending heroes and
        # Magic Mirror copies can have the same type, but never the same serial.
        for row in actors:
            serial, kind, x, y = row[:4]
            if kind != self.native_id or teams.get(serial) == 1:
                continue
            if self.actor is None:
                if self.position is not None and (x, y) != self.position:
                    continue
                if self.position is None and teams.get(serial) != 0:
                    continue
                self.actor = serial
            if serial == self.actor:
                if self.exit_reason == 2 and tick is not None:
                    # The live return sample is one tick after redeployment.
                    # 19.32.18 accepts powers on the second four-tick boundary
                    # after that command. Recall cannot shorten a cooldown.
                    self.ready_at = max(self.ready_at, ((tick + 3) // 4 + 1) * 4)
                hp, maximum = row[4:6] if len(row) >= 6 else (-1, -1)
                self.position, self.hp, self.maximum = (x, y), hp, maximum
                self.exit_reason = 1 if hp == 0 and maximum > 0 else 0
                if not self.exit_reason:
                    self.reviving_until = 0
                return
        # Absent samples alone are not a death. The bridge distinguishes
        # zero HP (1) from waiting for redeployment after Recall (2).
        if self.actor in exits:
            self.exit_reason = exits[self.actor]
            if self.exit_reason == 1:
                self.hp = 0
                # Older workers only report exits. Retain the last known
                # position in that case, never the position of a different hero.
                self.position = fallen.get(self.actor, self.position)

    def can_revive(self, tick):
        return (self.exit_reason == 1 and tick >= self.reviving_until and self.position is not None
                and all(0 <= v < 50 * TILE_UNITS for v in self.position))

    def snapshot(self, tick):
        ready = self.uses > 0 and tick >= self.ready_at
        state = {1: "dead", 2: "recalled"}.get(self.exit_reason, "ready" if ready else "alive")
        return {"state": state, "hp": self.hp, "maxHp": self.maximum, "uses": self.uses,
                "capacity": self.power.uses, "readyTick": self.ready_at, "revivable": self.can_revive(tick)}

    def new_aura(self, frames):
        if self.power.aura:
            for tick, rows in frames:
                for serial, source, *_ in rows:
                    if source == self.power.aura and serial != self.last_aura:
                        return tick, serial

    def observe_power(self, frames):
        # A lethal hit can trigger an ability automatically. A manual cast
        # has already consumed a use and started its cooldown.
        if aura := self.new_aura(frames):
            tick, self.last_aura = aura
            if self.activate(tick - 1):
                return tick - 1
        if self.exit_reason == 1 and self.power.uses == 1:
            self.uses = 0
        return None


def card_capture(view, signals, pool):
    """Fetch the missing card inputs without changing the user's display settings."""
    layers = view.layers | {"actors", "actor-health"}
    if not view.spells and getattr(pool, "spell_frames_available", False):
        powers = equipment_powers()
        if any(powers.get(item, {}).get("aura") for gear in signals.gear.values() for item, _ in gear):
            layers = layers | {"spells"}
    return replace(view, layers=layers)


def keep_display_layers(view, response):
    """Drop observations captured only for cards before sending the replay."""
    response["visualization"]["layers"] = sorted(view.layers)
    if not view.spells:
        response.pop("spellFrames", None)
    if not view.synchronized or "actors" not in view.layers:
        response.pop("actorVisualFrames", None)
        response.pop("actorExits", None)
    if view.layers.isdisjoint({"actors", "actor-health"}):
        response.pop("actorFrames", None)
        response["visualization"].pop("actorSampleCount", None)
    elif not view.actor_health:
        response["actorFrames"] = [[tick, [row[:4] for row in rows]] for tick, rows in response["actorFrames"]]


def replay_hero_frames(signals, orders, replay):
    """Build sparse card updates and track only the equipment that actually activated."""
    powers = equipment_powers()
    actions = iter(o for o in orders if o.get("kind") in ("hero", "hero_ability") and o.get("status") != "rejected")
    action = next(actions, None)
    spells = iter(replay.get("spellFrames", ()))
    spell = next(spells, None)
    departures = iter(sorted(replay.get("actorExits", ())))
    departure = next(departures, None)
    heroes, updates = {}, {}
    for (tick, rows), (_, visuals) in zip(replay["actorFrames"], replay["actorVisualFrames"], strict=True):
        while action and action["tick"] <= tick:
            source = action["sourceId"]
            identity = signals.heroes.get(source)
            if identity is not None and action["kind"] == "hero":
                gear = signals.gear.get(identity, ())
                power = equipment_power((powers[item], level) for item, level in gear)
                heroes[source] = DeployedHero(identity, power)
            elif source in heroes:
                hero = heroes[source]
                # Saved commands omit the live receipt. Each successful Axe
                # cast creates a new storm at tick + 1, including auto casts.
                observed = hero.power.uses > 1 and hero.power.aura and "spellFrames" in replay
                if not observed and hero.activate(action["tick"]):
                    signals.activate(identity, action["tick"])
            action = next(actions, None)
        zones, exits = [], {}
        while spell and spell[0] <= tick:
            zones.append(spell)
            spell = next(spells, None)
        while departure and departure[0] <= tick:
            exits[departure[1]] = departure[2]
            departure = next(departures, None)
        if not heroes:
            continue
        teams = {v[0]: v[1] for v in visuals}
        for source, hero in heroes.items():
            hero.observe(rows, teams, exits, {})
            automatic = hero.observe_power(zones)
            if automatic is not None:
                signals.activate(hero.native_id, automatic)
            current = hero.snapshot(tick)
            current.pop("revivable")
            timeline = updates.setdefault(source, [])
            if not timeline or timeline[-1][1] != current:
                timeline.append([tick, current])
    return updates
