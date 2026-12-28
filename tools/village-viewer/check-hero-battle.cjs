// Run with the 19.32.18 native launcher on 8795. This uses an in-memory
// army file and only closes sessions started by this check. Pass --hide-layers
// to repeat the desktop flow without rendering actors, HP or spells in the replay.
const assert = require("node:assert/strict");
const path = require("node:path");
const {chromium} = require("playwright");

const home = "http://127.0.0.1:8795";
const hideLayers = process.argv.includes("--hide-layers");
const king = "Barbarian King", queen = "Archer Queen", revive = 26000098;
const army = {
  format_version: 2,
  units: [{id: 4000005, level: 1, count: 2}, {id: 4000059, level: 1, count: 1}],
  heroes: [
    {id: king, level: 115, equipment: [{id: "Blizzard Axe", level: 33}, {id: "Earthquake Boots", level: 18}]},
    {id: queen, level: 1, equipment: [{id: "Archer Puppet", level: 1}]},
  ],
  spells: [{id: revive, level: 5, count: 2}], sieges: [], squads: [],
};

async function check(browser, mobile) {
  const viewport = mobile ? {width: 390, height: 844} : {width: 1480, height: 870};
  const page = await browser.newPage({viewport, hasTouch: mobile});
  page.setDefaultTimeout(18000);
  const failures = [], storms = new Set();
  let state, id;
  const card = source => page.locator('#composition-units button[data-source="' + source + '"]');
  const tap = locator => mobile ? locator.tap() : locator.click();
  const shot = async name => {
    if (process.env.HERO_SCREENSHOTS) await page.screenshot({
      path: path.join(process.env.HERO_SCREENSHOTS, viewport.width + "-" + name + ".png"),
    });
  };
  const wait = async (condition, message) => {
    const start = Date.now();
    while (!condition()) {
      assert.ok(!failures.length, failures.join("\n"));
      if (Date.now() - start > 18000) throw Error(message + " " + JSON.stringify(state?.heroStates));
      await page.waitForTimeout(35);
    }
  };
  page.on("pageerror", error => failures.push(error.message));
  page.on("response", async response => {
    const url = new URL(response.url());
    if (!url.pathname.startsWith("/api/live")) return;
    try {
      if (!response.ok()) failures.push(await response.text());
      else if (url.pathname.endsWith("/step") || url.pathname === "/api/live") {
        const next = await response.json();
        if (next.status === "closed") return;
        id = next.id;
        state = next;
        for (const [, rows] of next.spellFrames ?? []) {
          for (const [serial, type] of rows) if (type === 26000148) storms.add(serial);
        }
      }
    } catch (error) {
      if (!page.isClosed()) failures.push(error.message);
    }
  });
  async function drop(source) {
    await tap(card(source));
    const board = page.locator("#board"), r = await board.boundingBox();
    const y = Math.round(r.y + r.height * .54);
    for (let x = Math.floor(r.x + r.width - 10); x > r.x + r.width / 2; x -= Math.max(3, Math.floor(r.height / 100))) {
      await page.mouse.move(x, y);
      if (await board.getAttribute("data-cursor") === "target") {
        if (mobile) await page.touchscreen.tap(x, y);
        else await page.mouse.click(x, y);
        return;
      }
    }
    throw Error("No deployment tile at the edge of the village");
  }
  const hero = source => state?.heroStates?.[source];
  const portrait = (source, status) => card(source).and(page.locator('[data-hero-state="' + status + '"]'));
  try {
    await page.goto(home + "/?layout=th19-2f03efe41b696c5f&lang=zh-CN");
    await page.locator('html[data-native-build="190032019"]').waitFor();
    await page.locator("#view-subtitle").filter({hasText: "个物件"}).waitFor();
    await page.locator("#view-message").waitFor({state: "hidden"});
    if (await page.locator("#toggle-inference").getAttribute("aria-expanded") !== "true") {
      await page.locator("#toggle-inference").click();
    }
    await page.locator("#import-replay:enabled").waitFor({state: "attached"});
    await page.locator("#composition-file").setInputFiles({
      name: "hero-test.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(army)),
    });
    await card(king).waitFor({state: "attached"});
    if (!mobile) {
      await page.locator("#inference-mode-planned").click();
      await drop(king);
      const action = page.locator("#deployment-action");
      for (const when of [1, 8, 17, 9]) {
        await page.locator("#deployment-second").fill(String(when));
        await action.click();
        if (when === 8) assert.match(await page.locator("#deployment-hint").textContent(), /冷却/);
      }
      assert.equal(await page.locator("#deployment-orders li").count(), 4);
      assert.ok(await action.isHidden());
      console.log("Plan accepts 1, 9 and 17s, blocks the early use at 8s");
    }
    await page.locator("#inference-mode-live").click();
    await page.locator("#run-inference").click();
    await page.locator('#live-battle[data-phase="preparing"]').waitFor({state: "attached"});
    await page.locator("#battle-field").waitFor();
    await drop(king);
    await portrait(king, "ready").waitFor();
    assert.equal(hero(king).uses, 3);
    await shot("ready");
    await tap(card(king));
    await portrait(king, "alive").waitFor();
    assert.equal(hero(king).uses, 2);
    assert.ok(await card(king).isDisabled());
    await shot("cooldown");
    if (mobile) {
      assert.ok(await card(king).locator(".unit-health").isVisible());
      await drop(queen);
      await portrait(queen, "dead").waitFor({timeout: 40000});
      await tap(card(revive));
      await tap(card(queen).and(page.locator("[data-revive-target]")));
      await card(queen).and(page.locator("[data-reviving]:disabled")).waitFor({timeout: 2500});
      await shot("reviving");
      await wait(() => hero(queen)?.hp > 0, "touch Revive did not restore HP");
      await portrait(queen, "alive").waitFor();
      assert.equal(await card(queen).getAttribute("data-reviving"), null);
      await shot("revived");
      await tap(page.getByRole("button", {name: "暂停", exact: true}).first());
      await wait(() => state.status === "paused", "pause before closing");
      assert.deepEqual(failures, []);
      console.log("390px · touch deployment, ability and portrait Revive passed");
      return;
    }
    await page.locator("#field-pause").click();
    await wait(() => state.status === "paused", "pause");
    const paused = state.tick;
    await page.waitForTimeout(1100);
    assert.equal(state.tick, paused);
    await page.locator("#field-pause").click();
    await page.locator("#field-tools").click();
    await page.locator('#live-rate button[data-speed="4"]').click();
    await page.locator("#field-focus").click();
    for (const remaining of [1, 0]) {
      await portrait(king, "ready").waitFor();
      await tap(card(king));
      await wait(() => hero(king)?.uses === remaining, "storm not counted");
      await portrait(king, "alive").waitFor();
    }
    assert.equal(storms.size, 3);
    const uses = state.events.filter(order => order.kind === "hero_ability");
    assert.equal(uses.length, 3);
    assert.ok(uses.every((order, i) => order.status === "applied" && (!i || order.tick - uses[i - 1].tick >= 500)));
    assert.ok(await card(king).isDisabled());
    await shot("spent");
    console.log("Three native storms at ticks", uses.map(order => order.tick), "with paused and 4× clocks");
    await drop(queen);
    await portrait(queen, "dead").waitFor();
    assert.ok(await card(queen).isDisabled());
    await shot("dead");
    await tap(card(revive));
    await card(queen).and(page.locator("[data-revive-target]")).waitFor();
    await shot("target");
    await card(queen).dblclick();
    await wait(() => hero(queen)?.hp > 0, "Revive did not restore HP");
    assert.equal(hero(queen).state, "alive");
    assert.equal(state.remaining.find(row => row.source_id === revive).count, 1);
    assert.equal(state.events.filter(row => row.kind === "spell" && row.status === "applied").length, 1);
    await shot("revived");
    console.log("Double tap spent one spell, Queen returned with", hero(queen).hp, "HP");
    await page.locator("#field-finish").click();
    const response = page.waitForResponse(r => new URL(r.url()).pathname.endsWith("/replay") && r.request().method() === "POST");
    if (hideLayers) {
      await page.locator("#live-replay:visible").waitFor();
      if (!await page.locator("#replay-layer-actors").isVisible()) await page.locator("#replay-options summary").click();
      for (const id of ["actors", "actor-health", "spells"]) await page.locator("#replay-layer-" + id).uncheck();
    }
    await page.locator("#live-replay").click();
    const replay = await (await response).json();
    assert.equal(replay.matchesRecording, true);
    if (hideLayers) assert.ok(!replay.actorFrames && !replay.actorVisualFrames && !replay.spellFrames);
    assert.equal(replay.motionEvents.repeats[28000000].length, 2);
    const seek = page.locator("#replay-seek");
    await seek.waitFor();
    const frames = replay.inventory.heroFrames;
    const fallen = frames[queen].find(([, hero]) => hero.state === "dead");
    const back = frames[queen].find(([tick, hero]) => tick > fallen[0] && hero.hp > 0);
    const afterFirst = frames[king].find(([, hero]) => hero.uses === 2);
    const reserve = name => page.locator('#replay-reserve-units [data-source="' + name + '"]');
    for (const [tick, status] of [fallen, back, fallen]) {
      await seek.fill(String(tick * replay.tickMs));
      await reserve(queen).and(page.locator('[data-hero-state="' + status.state + '"]')).waitFor();
    }
    await seek.fill(String(afterFirst[0] * replay.tickMs));
    assert.equal(await reserve(king).locator(".unit-count").textContent(), "2");
    await shot("replay");
    console.log("Native replay reproduces final tick, destruction and stars");
  } catch (error) {
    await shot("failed");
    throw error;
  } finally {
    if (id) await page.request.post(home + "/api/live/" + id + "/step", {data: {control: "close"}}).catch(() => {});
    await page.close();
  }
  assert.deepEqual(failures, []);
}

(async () => {
  const browser = await chromium.launch({channel: "chrome"});
  try {
    await check(browser, false);
    if (!hideLayers) await check(browser, true);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
