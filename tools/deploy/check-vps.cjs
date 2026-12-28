// Run against an idle Docker test instance through the same SSH forward as a user.
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const {chromium} = require('playwright');
const base = 'http://127.0.0.1:' + (process.env.COCHELPER_TEST_PORT || '8795');
const layout = 'th7-0482fd0344714c78';

async function main() {
  const browser = await chromium.launch({channel: 'chrome'});
  let page, session;
  try {
    page = await browser.newPage({viewport: {width: 1440, height: 960}});
    page.setDefaultTimeout(30000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('response', r => {
      if (r.status() >= 400) errors.push(r.status() + ' ' + new URL(r.url()).pathname);
    });
    const info = await (await page.request.get(base + '/health')).json();
    assert.equal(info.runtime, 'docker');
    assert.equal(info.build, 190032019);
    assert.equal(info.live, true);
    const cross = await page.request.post(base + '/api/scene', {
      headers: {Origin: 'https://foreign.invalid'}, data: {},
    });
    assert.equal(cross.status(), 403);
    const home = async () => {
      const [scene] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname === '/api/scene'),
        page.goto(base + '/?lang=zh-CN&layout=' + layout),
      ]);
      assert.equal(scene.request().postDataJSON().layout, layout);
      assert.equal(scene.status(), 200);
      await page.locator('#view-subtitle').filter({hasText:'个物件'}).waitFor();
      await page.locator('#import-replay:enabled').waitFor();
      await page.locator('#view-message').waitFor({state: 'hidden'});
      // Use the single-archer example so all troops are deployed and scoring can finish.
      const archer = page.locator('#composition-select option').filter({hasText: '单个弓箭手'}).first();
      await page.selectOption('#composition-select', await archer.getAttribute('value'));
    };
    // Pick the center of tile (25, 1) on the unzoomed isometric board.
    const deploy = async () => {
      const board = page.locator('#board');
      const position = await board.evaluate(el => {
        const toolbar = document.querySelector('.map-toolbar');
        const footer = document.querySelector('.viewport-footer');
        const width = el.clientWidth, height = el.clientHeight;
        const top = toolbar.offsetTop + toolbar.offsetHeight + 4;
        const bottom = getComputedStyle(footer).getPropertyValue('--side-tools') ? height - 5 : footer.offsetTop - 8;
        const padding = Math.min(124, Math.max(102, width * .15));
        const scale = Math.min((width - padding) / 2400, (bottom - top) / 1881);
        return {x: width / 2 + 24 * 24 * scale, y: (top + bottom) / 2 + (27 * 18 - 882.5) * scale};
      });
      await board.click({position});
    };
    const after = async (pathname, action) => {
      const [reply] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname.endsWith(pathname) && r.request().method() === 'POST'),
        action(),
      ]);
      assert.equal(reply.status(), 200, (await reply.text()).slice(0, 200));
      return reply.json();
    };
    await home();
    await page.click('#inference-mode-planned');
    await page.click('#composition-units button[data-source="4000001"]');
    await deploy();
    await page.locator('#deployment-orders li').first().waitFor();
    const plan = await after('/api/inference', () => page.click('#run-inference'));
    assert.equal(plan.result.finalTick, 11250);
    assert.equal(plan.result.scoreFinalized, true);
    console.log('Planned attack completed', plan.result);

    await home();
    await page.click('#inference-mode-live');
    const start = await after('/api/live', () => page.click('#run-inference'));
    session = start.id;
    assert.equal(start.status, 'preparing');
    if (Object.hasOwn(info, 'liveBusy')) {
      assert.equal((await (await page.request.get(base + '/health')).json()).liveBusy, true);
    }
    // The training field uses a different camera. Return to the planning
    // controls before using the same tile and pause/speed buttons.
    if (await page.locator('#field-tools').count()) {
      await page.click('#field-tools');
      await page.locator('#field-focus').waitFor();
    }
    await page.click('#composition-units button[data-source="4000001"]');
    await deploy();
    const phase = value => page.locator('#live-battle[data-phase="' + value + '"]').waitFor({state: 'attached'});
    await phase('running');
    await page.click('#live-pause');
    await phase('paused');
    await page.click('#live-pause');
    await phase('running');
    await page.click('#live-rate [data-speed="4"]');
    await phase('finished');
    if (Object.hasOwn(info, 'liveBusy')) {
      assert.equal((await (await page.request.get(base + '/health')).json()).liveBusy, false);
    }
    const [download] = await Promise.all([page.waitForEvent('download'), page.click('#live-download')]);
    const file = await download.path();
    const recording = JSON.parse(await fs.readFile(file, 'utf8'));
    assert.equal(recording.build, '19.32.18');
    assert.ok(recording.document.cmd.length > 0);
    const replay = await after('/replay', () => page.click('#live-replay'));
    assert.equal(replay.matchesRecording, true);
    assert.equal(replay.result.scoreFinalized, true);
    await home();
    const imported = await after('/api/replay', () => page.setInputFiles('#replay-file', file));
    assert.equal(imported.matchesRecording, true);
    for (const key of ['stars', 'destruction', 'finalTick']) {
      assert.equal(imported.result[key], recording.result[key]);
    }
    assert.deepEqual(errors, []);
    console.log('Live deployment, pause, resume, download, replay and import passed', recording.result);
  } finally {
    if (session) {
      await page.request.post(base + '/api/live/' + session + '/step',
        {data: {control: 'close'}, timeout: 3000}).catch(() => {});
    }
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
