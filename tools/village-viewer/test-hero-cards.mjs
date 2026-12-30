import test from "node:test";
import assert from "node:assert/strict";
import {equipmentRemaining, heroBadge, heroPower, plannedCasts, plannedPower, portraitAction, REVIVE_SPELL} from "./web/hero-cards.js";

const king = "Barbarian King";
const equipment = new Map([
  ["Axe", {power: {uses: 3, intervalMs: {1: 6500, 33: 8000}}}],
  ["Boots", {power: {uses: 1}}],
  ["Passive", {power: {uses: 0}}],
]);

test("each equipment slot consumes its own charges and passives never run out", () => {
  const sequence = uses => [0, 1, 2, 3, 4].map(casts => equipmentRemaining(uses, casts));
  assert.deepEqual(sequence(3), [3, 2, 1, 0, 0]);
  assert.deepEqual(sequence(1), [1, 0, 0, 0, 0]);
  assert.deepEqual(sequence(0), [null, null, null, null, null]);
  assert.equal(equipmentRemaining(undefined, 3), null);
  const orders = [{kind: "hero", source_id: king}, {kind: "hero_ability", source_id: "Archer Queen"},
    {kind: "hero_ability", source_id: king}];
  assert.equal(plannedCasts(orders, king).length, 1);
  orders.pop();
  assert.equal(plannedCasts(orders, king).length, 0);
});

test("a single button triggers a pair of active items, then only the axe", () => {
  const power = heroPower([{id: "Boots", level: 1}, {id: "Axe", level: 33}], equipment);
  assert.deepEqual(power, {uses: 3, intervalMs: 8000});
  assert.equal(heroPower([{id: "Passive", level: 1}], equipment).uses, 0);
  const orders = [1, 17].map(second => ({kind: "hero_ability", source_id: king, second}));
  orders.push({kind: "hero", source_id: king, second: 1});
  assert.deepEqual(plannedPower(power, orders, king, 9), {remaining: 1, cooling: false});
  assert.equal(plannedPower(power, orders, king, 10).cooling, true);
  assert.equal(plannedPower(power, orders, king, 8).cooling, true);
});

test("only a fallen, targetable hero can be revived from the bar", () => {
  const ready = {state: "ready"}, dead = {state: "dead", revivable: true};
  assert.deepEqual(portraitAction(ready, king, null, 1), {kind: "hero_ability", source_id: king});
  for (const state of [ready, {state: "alive"}, {state: "recalled"}, {...dead, revivable: false}])
    assert.equal(portraitAction(state, king, REVIVE_SPELL, 1), null);
  assert.equal(portraitAction(dead, king, null, 1), null);
  assert.equal(portraitAction(dead, king, REVIVE_SPELL, 0), null);
  assert.deepEqual(portraitAction(dead, king, REVIVE_SPELL, 1),
    {kind: "spell", source_id: REVIVE_SPELL, target_hero: king});
});

test("the cooldown is driven by simulation ticks and a spent hero stays alive", () => {
  const badge = (hero, tick, target = false) => heroBadge(hero, tick, 16, target, key => key);
  const hero = {state: "alive", readyTick: 600, uses: 2, capacity: 3};
  assert.deepEqual(badge(hero, 100), {badge: "2", seconds: 8, status: "hero_cooling"});
  assert.equal(badge(hero, 599).seconds, 1);
  assert.equal(badge({...hero, state: "ready"}, 600).status, "hero_uses_left");
  assert.equal(badge({...hero, uses: 0}, 100).status, "hero_alive");
  assert.equal(badge({...hero, state: "dead"}, 600).status, "hero_dead");
  assert.equal(badge({...hero, state: "dead"}, 600, true).status, "hero_revive_target");
  assert.deepEqual(badge({...hero, state: "dead", reviving: true}, 600),
    {badge: "♥", status: "hero_reviving"});
});
