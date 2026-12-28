import test from "node:test";
import assert from "node:assert/strict";
import {CASTLE_DATA, deploymentRoster, plannedRemaining} from "./web/deployment-roster.js";

const unit = (id, count, level = 1) => ({id, count, level});
const hero = {id:"Grand Warden", level:90, equipment:[{id:"Rage Gem", level:18}], pet:{id:"Poison Lizard", level:15}};
const army = {
  format_version:2, units:[unit(4000058, 2)], heroes:[hero],
  spells:[unit(26000098, 5, 4)], sieges:[unit(4000188, 2)],
  castle:{units:[unit(4000058, 4)], spells:[unit(26000098, 2, 5), unit(26000120, 1)],
    sieges:[unit(4000188, 2), unit(4000051, 1)]}
};

test("a shared army keeps attachments and separates troop stock from a single garrison drop", () => {
  const original = structuredClone(army);
  const cards = deploymentRoster(army);
  assert.deepEqual(cards.find(row => row.kind === "hero").hero, hero);
  const castle = cards.find(row => row.kind === "castle");
  assert.equal(castle.source_id, CASTLE_DATA);
  assert.equal(castle.count, 1);
  assert.equal(castle.passengers, 4);
  assert.equal(cards[0].count, 2);
  const sieges = cards.filter(row => row.kind === "siege");
  assert.deepEqual(sieges.map(row => [row.source_id, row.count, row.stock, row.donated]),
    [[4000188, 1, 2, 2], [4000051, 1, 0, 1]]);
  for (const used of [castle, ...sieges]) {
    assert.equal(plannedRemaining(cards[0], [used]), 2);
    for (const row of [castle, ...sieges]) assert.equal(plannedRemaining(row, [used]), 0);
  }
  const spells = cards.filter(row => row.kind === "spell");
  assert.deepEqual(spells.map(row => [row.count, row.level, row.donated]), [[7, 4, 2], [1, 1, 1]]);
  assert.equal(plannedRemaining(spells[0], [{source_id:26000098, count:6}]), 1);
  assert.deepEqual(army, original);
});

test("switching to an old army removes hero and castle cards and restores visual levels", () => {
  const old = {format_version:1, units:[{source_id:4000000, count:12, level:9}]};
  assert.deepEqual(deploymentRoster(old, {4000000:10}), [{kind:"troop",source_id:4000000,count:12,level:10}]);
  assert.deepEqual(deploymentRoster(undefined), []);
});
