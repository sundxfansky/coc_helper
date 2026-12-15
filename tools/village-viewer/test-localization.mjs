import test from "node:test";
import assert from "node:assert/strict";
import {armyLabel, englishName, label} from "./web/village-labels.js";
import {localItems,trialArmy} from "./web/village-trial.js";

test("English labels separate internal names without changing the saved army", () => {
  const unit={name:"InfernoDragon",id:"capital:InfernoDragon",levels:[1],images:{},
    stats:{1:{dps:65,hp:100,delay:1000}}};
  const data={villageUnits:{capital:[unit]}, capitalSpells:[]};
  const items=localItems(data,"capital","en");
  const army=trialArmy(items,{units:[{id:unit.id,level:1,count:1}]});
  assert.equal(army[unit.id].name,"Inferno Dragon");
  assert.equal(army[unit.id].members[0].actor,unit.id);
  assert.equal(unit.name,"InfernoDragon");
  assert.equal(localItems(data,"capital","fr").units[0].name,"Dragon de l’enfer");
  assert.equal(englishName("BagOfFrostmites"),"Bag of Frostmites");
  assert.equal(label("EmptyHeroFlag","en"),"Hero Banner");
  assert.equal(label("CapitalPeakDistrict","en"),"Capital Peak");
  assert.equal(label("CapitalPeakDistrict","fr"),"Sommet de la capitale");
});

test("legacy army display titles are localized without translating custom names", () => {
  const original="HDV 19 - Hydra + Ballons fusée (Clash Compass)";
  assert.equal(armyLabel(original,"en"),"TH 19 - Hydra + Rocket Balloons (Clash Compass)");
  assert.equal(armyLabel(original,"fr"),original);
  for(const custom of ["Mon armée", "HDV 19 - Mon village", "Les Ballons fusée"])
    assert.equal(armyLabel(custom,"en"),custom);
});

test("Chinese labels translate display names without rewriting catalogue IDs or saves", () => {
  assert.equal(label("Wizard Tower", "zh-CN"), "法师塔");
  assert.equal(label("CapitalPeakDistrict", "zh-CN"), "都城之巅");
  assert.equal(label("Super Giant Barracks", "zh-CN"), "超级巨人训练营");
  assert.equal(label("Rage Spell Factory", "zh-CN"), "狂暴法术工厂");
  assert.equal(label("Future Building", "zh-CN"), "Future Building");
  assert.equal(armyLabel("我的 Hydra 阵容", "zh-CN"), "我的 Hydra 阵容");
  const unit = {id:"capital:InfernoDragon", name:"InfernoDragon"};
  const data = {villageUnits:{capital:[unit]}, capitalSpells:[]};
  const entry = localItems(data,"capital","zh-CN").units[0];
  assert.equal(entry.name,"地狱飞龙");
  assert.equal(entry.id,unit.id);
  assert.equal(entry.alias,"InfernoDragon");
  assert.equal(unit.name,"InfernoDragon");
});
