// Use an idle, disposable Docker 19.32.18 instance with the default two live slots.
// This creates a test guest army in its persistent volume.
const assert = require("node:assert/strict");
const {chromium} = require("playwright");
const base = "http://127.0.0.1:" + (process.env.COCHELPER_TEST_PORT || "8795");
const url = base + "/?lang=zh-CN&layout=th7-0482fd0344714c78";
const shot = (page, name) => process.env.GUEST_CHECK_DIR &&
  page.screenshot({path:process.env.GUEST_CHECK_DIR + "/" + name + ".png", animations:"disabled"});
const owner = page => page.locator("html").getAttribute("data-guest");
const livePath = state => "/api/live/" + state.id;
const post = (page, path, data) => page.request.post(base + path, {data});
const studio = (page, op, args) => post(page, "/api/studio", {op, ...args});

async function apiReply(response, expected=200) {
  const data = await response.json();
  assert.equal(response.status(), expected, data.error);
  return data;
}

async function after(page, route, action, expected=200) {
  const [response] = await Promise.all([
    page.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === route),
    action(),
  ]);
  return {data:await apiReply(response, expected), request:response.request().postDataJSON()};
}

async function counts(page, active, waiting) {
  const info = await apiReply(await page.request.get(base + "/health"));
  assert.equal(info.runtime, "docker");
  assert.deepEqual([info.liveSlots, info.workers, info.liveActive, info.liveWaiting, info.liveBusy],
    [2, 3, active, waiting, Boolean(active || waiting)]);
}

async function home(page) {
  await page.goto(url, {waitUntil:"domcontentloaded"});
  await page.locator("#view-subtitle").filter({hasText:"个物件"}).waitFor();
  await page.locator("#view-message").waitFor({state:"hidden"});
  await page.locator("#import-replay:enabled").waitFor({state:"attached"});
  const archer = page.locator("#composition-select option").filter({hasText:"单个弓箭手"}).first();
  await page.selectOption("#composition-select", await archer.getAttribute("value"));
}

async function library(page, expected) {
  await page.click("#mode-play");
  await page.click("#library");
  await page.locator("#saves[open]").waitFor();
  assert.equal(await page.locator("#saves-list .save-entry").count(), expected);
  await page.click("#saves [data-close]");
}

async function history(page, expected) {
  await page.click("#guest-replays summary");
  const list = page.locator("#guest-replay-list li");
  if (expected) await list.nth(expected - 1).waitFor();
  else await page.locator("#guest-replay-status").filter({hasText:"完成战斗后"}).waitFor();
  assert.equal(await list.count(), expected);
}

async function dataIsolation(a, b) {
  await a.goto(base + "/army-editor?lang=zh-CN");
  const guest = await owner(a);
  assert.match(guest, /^[0-9a-f]{32}$/);
  await a.click('#army-items [data-id="4000001"]');
  await a.fill("#army-name", "私人配兵");
  const army = await after(a, "/api/army-library", () => a.click("#army-save"));
  await a.reload();
  await a.locator("#army-library-select option").filter({hasText:"私人配兵"}).waitFor({state:"attached"});
  const other = await apiReply(await b.request.get(base + "/api/army-library"));
  assert.deepEqual(other, []);
  await apiReply(await post(b, "/api/army-library", {...army.request, id:army.data.id, name:"Other"}), 400);
  assert.equal((await apiReply(await a.request.get(base + "/api/army-library")))[0].name, "私人配兵");
  await home(a);
  assert.equal(await owner(a), guest);
  assert.notEqual(await owner(b), guest);
  assert.equal(await a.evaluate(() => document.cookie.includes("cochelper_guest_")), false);
  await a.click("#open-settings");
  await a.click("#guest-name");
  assert.equal(await a.locator("#guest-id").innerText(), guest);
  assert.ok(await a.locator("#guest-settings").evaluate(panel =>
    panel.querySelector("p").getBoundingClientRect().top >= panel.querySelector("summary").getBoundingClientRect().bottom));
  await shot(a, "identity");
  await a.click("#settings-close");
  await library(a, 0);
  await a.click("#save");
  await a.waitForFunction(() => Object.keys(localStorage).some(key =>
    key.startsWith("guest:" + document.documentElement.dataset.guest + ":playground:editor:save:")));
  await home(a);
  await library(a, 1);
  await library(b, 0);
  console.log("Guest cookies, private army save, overwrite protection, layout save and reload passed");
}

async function start(page, position=0) {
  await page.click("#inference-mode-live");
  const reply = await after(page, "/api/live", () => page.click("#run-inference"), position ? 202 : 200);
  if (position) {
    assert.equal(reply.data.position, position);
    await page.locator("#live-queue[open] #queue-position").filter({hasText:"第 " + position + " 位"}).waitFor();
  } else {
    assert.equal(reply.data.status, "preparing");
    await preparing(page);
  }
  return reply;
}

async function preparing(page) {
  await page.locator('#live-battle[data-phase="preparing"]').waitFor({state:"attached"});
  await page.locator("#live-queue").waitFor({state:"hidden"});
}

async function deploy(page, troop=4000001) {
  await page.click('#composition-units button[data-source="' + troop + '"]');
  await page.locator("#board").press("ArrowRight");
  await page.keyboard.press("Enter");
}

async function deployLive(page) {
  if (await page.locator("#field-tools").isVisible()) await page.click("#field-tools");
  await deploy(page, 4000000);
  await page.locator('#live-battle[data-phase="running"]').waitFor({state:"attached"});
}

async function sharing(a, b, key) {
  assert.ok(key);
  await apiReply(await studio(b, "download", {key}), 400);
  await apiReply(await studio(b, "read", {key}), 400);
  const {link} = await apiReply(await studio(a, "share", {keys:[key]}));
  await apiReply(await studio(b, "revoke", {link}), 400);
  const {keys} = await apiReply(await studio(b, "open", {link}));
  assert.equal(keys.length, 1);
  assert.notEqual(keys[0], key);
  await apiReply(await studio(a, "revoke", {link}));
  await apiReply(await studio(b, "open", {link}), 400);
}

// Exercise actual worker leases without sending close or heartbeat requests.
// Opt in with --expiry to include the five-minute paused timeout.
async function expire([a,b,c], request, deployment) {
  const first = await apiReply(await post(a, "/api/live", request));
  const second = await apiReply(await post(b, "/api/live", request));
  const ticket = await apiReply(await post(c, "/api/live", request), 202);
  const step = (page, state, data) => post(page, livePath(state) + "/step", data);
  assert.equal((await apiReply(await step(a, first, deployment))).status, "running");
  assert.equal((await apiReply(await step(b, second, deployment))).status, "running");
  assert.equal((await apiReply(await step(b, second, {control:"pause"}))).status, "paused");
  await counts(a, 2, 1);
  const start = Date.now();
  for (const [seconds, active, page, state] of [[20,2,c,ticket], [60,1,a,first], [300,0,b,second]]) {
    await new Promise(resolve => setTimeout(resolve, Math.max(0, start + (seconds + 2) * 1000 - Date.now())));
    await counts(a, active, 0);
    await apiReply(await step(page, state, {}), 404);
    console.log("Abandoned session released after", seconds, "seconds");
  }
}

async function main() {
  const browser = await chromium.launch({channel:"chrome"});
  const pages = [];
  const errors = [];
  try {
    for (let i = 0; i < 4; i++) {
      const page = await browser.newPage({viewport:{width:1440, height:960}});
      page.setDefaultTimeout(22000);
      page.on("pageerror", e => errors.push(e.stack));
      page.on("response", r => {
        if (r.status() >= 400) errors.push(i + " " + r.status() + " " + new URL(r.url()).pathname);
      });
      pages.push(page);
    }
    const [a,b,c,d] = pages;
    await counts(a, 0, 0);
    await apiReply(await a.request.get(base + "/api/army-library"), 401);
    await home(b);
    await Promise.all([dataIsolation(a,b), home(c), home(d)]);
    const guests = await Promise.all(pages.map(owner));
    assert.equal(new Set(guests).size, 4);
    await apiReply(await b.request.get(base + "/api/army-library", {headers:{"X-COCHelper-Guest":guests[0]}}), 401);
    await Promise.all([a,b].map(page => page.selectOption("#composition-select", {label:"多兵种下兵练习"})));

    const [first, second] = await Promise.all([start(a), start(b)]);
    assert.notEqual(first.data.id, second.data.id);
    await counts(a, 2, 0);
    const aPath = livePath(first.data);
    await apiReply(await post(a, "/api/live", first.request), 409);
    await apiReply(await post(b, aPath + "/step", {control:"close"}), 404);
    await apiReply(await b.request.get(base + aPath + "/recording"), 404);
    await apiReply(await post(b, aPath + "/replay", {}), 404);
    const command = a.waitForRequest(r => new URL(r.url()).pathname === aPath + "/step" &&
      r.postDataJSON().action?.kind === "troop");
    await Promise.all([deployLive(a), deployLive(b)]);
    const deployment = (await command).postDataJSON();
    await a.click("#live-pause");
    await a.locator('#live-battle[data-phase="paused"]').waitFor({state:"attached"});
    const observe = (page, state) => post(page, livePath(state) + "/step", {}).then(response => apiReply(response));
    const paused = await observe(a, first.data);
    const running = await observe(b, second.data);
    assert.equal(paused.status, "paused");
    assert.equal(running.status, "running");
    await b.waitForResponse(async r => new URL(r.url()).pathname === livePath(second.data) + "/step" &&
      (await r.json()).tick > running.tick);
    assert.equal((await observe(a, first.data)).tick, paused.tick);
    await b.click("#live-pause");
    await b.locator('#live-battle[data-phase="paused"]').waitFor({state:"attached"});
    console.log("Two live deployments, independent clocks and independent pause passed");

    // Both live slots are in use. A scheduled attack must still get a worker.
    await d.click("#inference-mode-planned");
    await deploy(d);
    await d.locator("#deployment-orders li").first().waitFor();
    const plan = await after(d, "/api/inference", () => d.click("#run-inference"));
    assert.equal(plan.data.result.scoreFinalized, true);
    assert.equal(plan.data.recording.build, "19.32.18");
    await sharing(d, b, plan.data.studioKey);
    await home(d);
    console.log("Two simultaneous native sessions, planned scoring, private Studio and explicit share/revoke passed");

    const third = await start(c, 1);
    await shot(c, "queue");
    const fourth = await start(d, 2);
    await counts(a, 2, 2);
    await apiReply(await post(b, livePath(third.data) + "/step", {control:"close"}), 404);
    await d.setViewportSize({width:390, height:740});
    await shot(d, "queue-phone");
    assert.ok(await d.locator("#live-queue").evaluate(el => el.scrollWidth <= el.clientWidth));
    await after(d, livePath(fourth.data) + "/step", () => d.click("#queue-cancel"));
    await counts(a, 2, 1);
    await d.setViewportSize({width:1440, height:960});
    await home(d);
    await start(d, 2);
    await a.goto("about:blank");
    await preparing(c);
    await d.locator("#queue-position").filter({hasText:"第 1 位"}).waitFor();
    await counts(c, 2, 1);
    assert.equal((await apiReply(await post(c, livePath(third.data) + "/step", {}))).id, third.data.id);
    console.log("Queue positions, cancellation, rejoining at the back and navigation releasing the first slot passed");

    const recordingResponse = b.waitForResponse(r => new URL(r.url()).pathname === livePath(second.data) + "/recording");
    await b.click("#live-finish");
    await b.locator('#live-battle[data-phase="finished"]').waitFor({state:"attached"});
    const recording = await apiReply(await recordingResponse);
    assert.ok(recording.document.cmd.length);
    await preparing(d);
    await counts(b, 2, 0);
    await apiReply(await c.request.get(base + livePath(second.data) + "/recording"), 404);
    await apiReply(await post(c, livePath(second.data) + "/replay", {}), 404);
    await Promise.all([c.goto("about:blank"), d.goto("about:blank")]);
    await b.waitForFunction(async () => !(await (await fetch("/health")).json()).liveBusy);
    await counts(b, 0, 0);
    console.log("Completion admits the next guest, private live recording and both page exits passed");

    await Promise.all([home(b), home(c), home(d)]);
    await Promise.all([history(b, 1), history(c, 0), history(d, 1)]);
    await shot(b, "history");
    const play = b.locator("#guest-replay-list button").first();
    const imported = await after(b, "/api/replay", () => play.click());
    assert.equal(imported.data.matchesRecording, true);
    const [download] = await Promise.all([d.waitForEvent("download"), d.locator("#guest-replay-list button").nth(1).click()]);
    assert.ok(download.suggestedFilename().endsWith(".json"));
    d.once("dialog", dialog => dialog.accept());
    await d.locator("#guest-replay-list button").last().click();
    await d.locator("#guest-replay-status").filter({hasText:"完成战斗后"}).waitFor();

    await b.context().clearCookies();
    await home(b);
    assert.notEqual(await owner(b), guests[1]);
    await history(b, 0);
    await a.context().clearCookies();
    await home(a);
    await library(a, 0);
    assert.deepEqual(await apiReply(await a.request.get(base + "/api/army-library")), []);
    assert.deepEqual(errors, []);
    console.log("Guest replay persistence, playback, download, deletion, identity reset and isolation passed");
    if (process.argv.includes("--expiry")) await expire(pages, first.request, deployment);
  } catch (error) {
    if (errors.length) console.error(errors.slice(0, 5));
    await Promise.allSettled(pages.map((page, i) => shot(page, "failure-" + i)));
    throw error;
  } finally {
    await Promise.allSettled(pages.map(page => page.goto("about:blank")));
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
