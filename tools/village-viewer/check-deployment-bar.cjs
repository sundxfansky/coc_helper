// Run with the native 19.32.21 launcher on 8795. Each case uses a fresh
// Chrome profile. No saved army is created.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const base = 'http://127.0.0.1:' + (process.env.COCHELPER_TEST_PORT || '8795');
const list = '#composition-units';
const first = list + ' button[data-source="4000000"]';

// The scene and roster finish loading independently. Both can replace the card
// nodes. Wait before sending keyboard input or measuring the first card.
async function ready(page) {
  await page.locator('#view-subtitle').filter({hasText:'个物件'}).waitFor();
  await page.locator('#view-message').waitFor({state:'hidden'});
  await page.locator('#import-replay:enabled').waitFor({state:'attached'});
}

async function practiceArmy(page) {
  await page.locator('#composition-select').selectOption({label:'多兵种下兵练习'});
  await page.locator('#composition-units button[data-kind=hero]').first().waitFor({state:'attached'});
}

async function row(page, count) {
  const cards = await page.locator(list + ' button').evaluateAll(items => items.map(item => {
    const r = item.getBoundingClientRect();
    return {kind:item.dataset.kind, x:r.x, y:r.y, width:r.width, bottom:r.bottom};
  }));
  assert.equal(cards.length, count);
  assert.ok(cards.every((c, i) => c.width >= 44 && c.bottom <= page.viewportSize().height &&
    Math.abs(c.y - cards[0].y) <= 5 && (!i || c.x >= cards[i-1].x + cards[i-1].width)));
  assert.deepEqual([...new Set(cards.map(c => c.kind))], ['troop','siege','hero','spell']);
}

// Find a green tile with the real hover cursor, so changing the card size
// or the projection does not couple a deployment to one absolute pixel.
async function points(page) {
  const board = page.locator('#board');
  const r = await board.boundingBox();
  const y = Math.round(r.y + r.height * .54);
  const center = {x:Math.round(r.x + r.width / 2), y};
  await page.mouse.move(center.x, y);
  assert.equal(await board.getAttribute('data-cursor'), 'blocked');
  for (let x = Math.floor(r.x + r.width - 10); x > center.x; x -= Math.max(4,Math.floor(r.height / 100))) {
    await page.mouse.move(x, y);
    if (await board.getAttribute('data-cursor') === 'target') return {edge:{x,y}, center};
  }
  assert.fail('No deployment tile visible');
}

async function copyArmy(page) {
  const code = 'h0p8e8_14-2p7e24_19-1p3e39_48-7p4e52_60' +
    'i4x58-2x188d2x98u8x147-2x109-1x97-2x188s5x98-1x120';
  const link = 'https://link.clashofclans.com/cn?action=CopyArmy&army=';
  const deck = page.locator('.deployment-strip ' + list);
  const heroes = deck.locator('button[data-kind=hero]');
  const castle = deck.locator('button[data-kind=castle]');
  const siege = deck.locator('button[data-kind=siege]');
  await page.locator('.army-import-options summary').click();
  const submit = async army => {
    await page.locator('#army-link').fill(link + army);
    await page.locator('#import-army-link').click();
    await page.waitForFunction(() => document.getElementById('army-link').value === '');
  };
  await submit(code);
  assert.equal(await deck.locator('button').count(), 11);
  assert.deepEqual(await heroes.evaluateAll(items => items.map(c => c.dataset.source)),
    ['Barbarian King', 'Grand Warden', 'Archer Queen', 'Dragon Duke']);
  assert.equal(await heroes.locator('[data-kind=equipment]:visible').count(), 8);
  assert.equal(await heroes.locator('[data-kind=pet]:visible').count(), 4);
  const original = page.viewportSize();
  await page.setViewportSize({width:320, height:568});
  await page.evaluate(() => document.fonts.ready);
  assert.ok(await deck.locator('.unit-loadout-item, .unit-donation').evaluateAll(items =>
    items.length === 15 && items.every(el => el.clientWidth > 0 && el.scrollWidth <= el.clientWidth + 1)));
  await page.setViewportSize(original);
  await heroes.first().hover();
  await page.locator('#troop-hint').filter({hasText:/地震战靴[\s\S]*尖刺球[\s\S]*挖挖/}).waitFor();
  assert.equal(await siege.count(), 1);
  assert.equal(await castle.locator('.unit-count').innerText(), '×4');
  assert.match(await castle.getAttribute('aria-description'), /戈仑冰人/);
  const revive = deck.locator('button[data-source="26000098"]');
  assert.equal(await revive.locator('.unit-count').innerText(), '×7');
  assert.equal(await revive.locator('.unit-donation').innerText(), '援×2');
  await submit('u3x0');
  assert.equal(await deck.locator('button').count(), 1);
  assert.equal(await heroes.count(), 0);
  await submit(code);
  await page.locator('#inference-mode-live').click();
  await page.locator('#run-inference').click();
  await page.locator('#battle-field').waitFor();
  await castle.click();
  const {edge, center} = await points(page);
  await page.mouse.click(center.x, center.y);
  await page.locator('#field-hint.is-error').waitFor();
  assert.equal(await castle.locator('.unit-count').innerText(), '×4');
  const passengers = page.waitForResponse(async response => {
    if (!new URL(response.url()).pathname.endsWith('/step') || !response.ok()) return false;
    const {actors, actorVisuals} = await response.json();
    return actors?.filter((row, i) => row[1] === 4000058 && actorVisuals?.[i][1] === 0).length === 4;
  });
  await page.mouse.click(edge.x, edge.y);
  await passengers;
  assert.equal(await castle.isDisabled(), true);
  assert.equal(await siege.isDisabled(), true);
  await page.locator('#field-finish').click();
  await page.locator('#live-battle[data-phase=finished]').waitFor({state:'attached'});
  console.log('CopyArmy hero kits, spells, castle stock, re-import and first deployment passed');
}

async function desktop(page) {
  const bar = page.locator('.deployment-strip');
  await bar.waitFor();
  const size = page.locator('#settings-troop-size');
  const original = (await page.locator(first).boundingBox()).width;
  await page.locator('#open-settings').click();
  await size.press('Home');
  assert.ok((await page.locator(first).boundingBox()).width < original);
  await page.locator('#settings-close').click();
  await page.waitForFunction(width => document.querySelector('#composition-units button').offsetWidth === width, original);
  await page.locator('#open-settings').click();
  await page.locator('#settings-troop-bar').uncheck();
  await page.locator('#settings-apply').click();
  await page.reload();
  await ready(page);
  await page.locator('#inference-panel #composition-units button').first().waitFor();
  assert.equal(await bar.isVisible(), false);
  await page.locator('#open-settings').click();
  await page.locator('#settings-troop-bar').check();
  await size.press('ArrowLeft');
  await page.locator('#settings-apply').click();
  await page.reload();
  await ready(page);
  await page.locator('.deployment-strip ' + first + ':enabled').waitFor();
  await page.waitForFunction(width => {
    const card = document.querySelector('#composition-units button');
    return card?.offsetWidth > 0 && card.offsetWidth < width;
  }, original);
  await practiceArmy(page);
  await row(page, 20);
  await page.locator(first).press('End');
  assert.equal(await page.locator(':focus').getAttribute('data-kind'), 'spell');
  await page.waitForFunction(() => document.querySelector('#composition-units').scrollLeft > 0);
  await page.keyboard.press('Home');
  await page.waitForFunction(() => document.querySelector('#composition-units').scrollLeft === 0);
  await page.keyboard.press('Enter');
  assert.equal(await page.locator(first).getAttribute('aria-pressed'), 'true');
  await page.locator('#deployment-count').fill('2');
  const {edge, center} = await points(page);
  await page.mouse.click(center.x, center.y);
  await page.locator('#field-hint.is-error').waitFor();
  assert.equal(await page.locator('#deployment-orders li').count(), 0);
  await page.mouse.click(edge.x, edge.y);
  await page.locator('#deployment-orders li').waitFor();
  assert.equal(await page.locator(first + ' .unit-count').innerText(), '×16');
  await page.locator('#run-inference').click();
  await page.locator('.deployment-strip #replay-reserve-units .unit-card').first().waitFor();
  await page.locator('#show-final-result').click();
  await page.locator('#replay-result').waitFor();
  await page.locator('#restore-village').click();
  await page.locator('.deployment-strip ' + first + ':enabled').waitFor();
  await page.locator('#deployment-orders li button').click();
  assert.equal(await page.locator(first + ' .unit-count').innerText(), '×18');
  console.log('Desktop settings, planning, replay and undo passed');
}

async function mobile(page) {
  const touch = await page.context().newCDPSession(page);
  const send = (type, ...points) => touch.send('Input.dispatchTouchEvent', {type, touchPoints:points});
  const tap = point => page.touchscreen.tap(point.x, point.y);
  const bar = page.locator('.deployment-strip');
  const camera = await page.locator('.camera').boundingBox();
  assert.ok(camera.y + camera.height <= (await bar.boundingBox()).y);
  await page.locator('#toggle-inference').tap();
  await practiceArmy(page);
  await page.locator('#inference-mode-live').tap();
  await page.locator('#live-siege').selectOption('4000052');
  assert.equal(await page.locator(list + ' [data-kind=siege]').getAttribute('data-source'), '4000052');
  await page.locator('#live-siege').selectOption('4000051');
  await page.locator('#run-inference').tap();
  await page.locator('#battle-field').waitFor();
  assert.equal((await (await page.request.get(base + '/health')).json()).liveBusy, true);
  await row(page, 19);
  assert.equal((await page.locator('#board').boundingBox()).y, 0);
  assert.equal(await page.locator('.topbar').isVisible(), false);
  assert.equal(await page.locator('#view-message').isVisible(), false);
  await page.keyboard.press('Tab');
  assert.equal(await page.locator(':focus').getAttribute('id'), 'field-tools');
  await page.keyboard.press('Escape');
  await page.locator('#field-focus').tap();
  const scroll = page.locator(list);
  const r = await scroll.boundingBox();
  const y = Math.round(r.y + r.height/2);
  // The fling is asynchronous. An arrow tap during kinetic scrolling
  // cannot establish where the next long press will land.
  await scroll.evaluate(node => {
    window.swipeEnded = new Promise(resolve => node.addEventListener('scrollend', () => resolve(true), {once:true}));
  });
  await send('touchStart', {x:400,y});
  await send('touchMove', {x:260,y});
  await send('touchEnd');
  await page.waitForFunction(() => window.swipeEnded);
  assert.ok(await scroll.evaluate(node => node.scrollLeft > 10));
  assert.equal(await page.locator(list + ' [aria-pressed=true]').count(), 0);
  await page.locator('.deployment-strip .bar-arrow').first().tap();
  await page.waitForFunction(() => document.getElementById('composition-units').scrollLeft === 0);
  const unit = page.locator(first);
  const card = await unit.boundingBox();
  await send('touchStart', {x:Math.round(card.x + card.width / 2), y});
  await page.locator('#troop-hint').waitFor();
  await send('touchEnd');
  assert.equal(await unit.getAttribute('aria-pressed'), 'false');
  await unit.tap();
  const {edge,center} = await points(page);
  const commands = [];
  page.on('request', request => {
    if (!new URL(request.url()).pathname.endsWith('/step')) return;
    const {action, hold} = request.postDataJSON();
    if (action || hold) commands.push(action || hold);
  });
  const starting = {x:edge.x-110, y:edge.y};
  await send('touchStart', edge);
  await send('touchStart', edge, starting);
  await send('touchMove', edge, {x:starting.x-12, y:edge.y});
  await send('touchEnd');
  await page.waitForTimeout(250);
  assert.equal(await page.locator('#live-battle').getAttribute('data-phase'), 'preparing');
  assert.deepEqual(commands, [], 'pinch must not send a deployment');
  await tap(center);
  await page.locator('#field-hint.is-error').waitFor();
  assert.equal(await unit.locator('.unit-count').innerText(), '×18');
  const {edge:target} = await points(page);
  await send('touchStart', target);
  await page.waitForFunction(() => Number(document.querySelector('#composition-units .unit-count').textContent.slice(1)) < 17);
  await send('touchEnd');
  await page.locator('#live-battle[data-phase=running]').waitFor({state:'attached'});
  await page.waitForTimeout(300);
  const remaining = await unit.locator('.unit-count').innerText();
  await page.waitForTimeout(550);
  assert.equal(await unit.locator('.unit-count').innerText(), remaining, 'deployment continued after release');

  for (const kind of ['hero','siege']) {
    const button = page.locator(list + ' button[data-kind=' + kind + ']').first();
    await button.tap();
    await tap(target);
    await page.locator(list + ' button[data-ready][data-kind=' + kind + ']').waitFor();
    if (kind === 'hero') {
      await button.locator('.unit-health').waitFor();
      assert.ok(await button.locator('.unit-health').evaluate(hp => hp.value > 0 && hp.value <= hp.max));
    }
    const power = kind === 'hero' ? 'hero_ability' : 'siege_release';
    const source = await button.getAttribute('data-source');
    const receipt = page.waitForResponse(r => new URL(r.url()).pathname.endsWith('/step') &&
      r.request().postDataJSON().action?.kind === power);
    await button.tap();
    const response = await receipt;
    assert.ok(response.ok(), power);
    const event = (await response.json()).events.at(-1);
    assert.deepEqual([event.kind, String(event.source_id), event.status], [power, source, 'applied']);
    await page.locator(list + ' button[data-spent][data-kind=' + kind + ']').waitFor();
    assert.equal(await button.isDisabled(), true);
  }
  await page.locator(list + ' button[data-kind=spell]').first().tap();
  await tap(center);
  await page.waitForFunction(() => document.querySelector('[data-kind=spell] .unit-count').textContent === '×1');
  await page.locator('#field-pause').tap();
  await page.locator('#live-battle[data-phase=paused]').waitFor({state:'attached'});
  for (const [width,height] of [[390,844], [320,568], [568,320]]) {
    await page.setViewportSize({width,height});
    await page.waitForFunction(() => {
      const list = document.querySelector('#composition-units').getBoundingClientRect();
      const card = document.querySelector('#composition-units [aria-pressed=true]')?.getBoundingClientRect();
      return card && card.left >= list.left && card.right <= list.right;
    });
    await row(page, 19);
  }
  await page.locator('#field-tools').tap();
  assert.ok(await page.locator('#inference-panel').evaluate(e => e.scrollWidth <= e.clientWidth));
  await page.locator('#field-focus').tap();
  await page.setViewportSize({width:844, height:390});
  await page.locator('#field-pause').tap();
  await page.locator('#live-battle[data-phase=running]').waitFor({state:'attached'});
  await page.locator('#field-finish').tap();
  await page.locator('#live-replay').waitFor();
  assert.equal((await (await page.request.get(base + '/health')).json()).liveBusy, false);
  await page.locator('#replay-result #open-studio').tap();
  await page.locator('#rs-lanes .rs-lane button').first().waitFor();
  assert.ok(await page.locator('#rs-lanes .hero_ability').count());
  assert.ok(await page.locator('#rs-lanes .siege_release').count());
  await page.locator('#rs-back').tap();
  console.log('Swipe, long press, pinch, rejection, hold, hero, siege, spell, rotation and controls passed');
}

async function main() {
  const browser = await chromium.launch({channel:'chrome'});
  try {
    for (const touch of [false,true]) {
      const viewport = touch ? {width:844, height:390} : {width:1440, height:900};
      const page = await browser.newPage({viewport, isMobile:touch, hasTouch:touch});
      page.setDefaultTimeout(12000);
      const errors = [];
      let session;
      page.on('response', async response => {
        if (new URL(response.url()).pathname === '/api/live' && response.ok()) {
          session = (await response.json()).id;
        }
      });
      page.on('pageerror', e => errors.push(e.message));
      const response = await page.request.get(base + '/health');
      assert.equal((await response.json()).build, 190032022);
      await page.goto(base + '/?lang=zh-CN');
      await ready(page);
      await page.locator(first).waitFor();
      try {
        if (touch) await mobile(page);
        else {
          await desktop(page);
          await copyArmy(page);
        }
        assert.deepEqual(errors, []);
      } finally {
        // A failed gesture must not leave the worker busy for the next run.
        if (session) await page.request.post(base + '/api/live/' + session + '/step', {data:{control:'close'}});
        await page.close();
      }
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
