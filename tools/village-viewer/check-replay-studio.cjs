// Exercises the 19.32.21 launcher, native planning and both Replay Studio stages.
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const {chromium} = require('playwright');
const base = 'http://127.0.0.1:' + (process.env.COCHELPER_TEST_PORT || '8795');

async function main() {
  const browser = await chromium.launch({channel:'chrome'});
  const page = await browser.newPage({viewport:{width:1440,height:900}});
  page.setDefaultTimeout(18000);
  const errors = [];
  page.on('pageerror', e => {errors.push(e.message); console.error(e.stack)});
  page.on('response', r => {
    if (r.status() >= 400) errors.push(r.status() + ' ' + new URL(r.url()).pathname);
  });
  const shot = async name => {
    if (process.env.STUDIO_CHECK_DIR) await page.screenshot({path:process.env.STUDIO_CHECK_DIR+'/'+name+'.png'});
  };
  const studioCall = async (op, action) => {
    const [response] = await Promise.all([page.waitForResponse(r =>
      new URL(r.url()).pathname === '/api/studio' && r.request().postDataJSON().op === op),action()]);
    const data = await response.json();
    assert.ok(response.ok(), data.error || op);
    await page.locator('#rs-busy').waitFor({state:'hidden'});
    return data;
  };
  try {
    const health = await (await page.request.get(base+'/health')).json();
    assert.equal(health.build, 190032022);
    await page.goto(base+'/?lang=zh-CN');
    await page.locator('#view-subtitle').filter({hasText:'个物件'}).waitFor();
    await page.locator('#view-message').waitFor({state:'hidden'});
    const levels = page.locator('#all-levels');
    if (await levels.isVisible()) await levels.check();
    await page.locator('#composition-select').selectOption({label:'野蛮人和弓箭手'});
    const first = page.locator('#composition-units button[data-kind=troop]').first();
    await first.click();
    await page.locator('#board').press('ArrowRight');
    assert.ok(await page.locator('#aim-status').textContent());
    await page.keyboard.press('Enter');
    await page.locator('#deployment-orders li').waitFor();
    await page.locator('#run-inference').click();
    const pause = page.locator('#replay-pause');
    const seek = page.locator('#replay-seek');
    await pause.click();
    assert.equal(await pause.innerText(), '继续');
    await seek.press('Home');
    assert.equal(await seek.inputValue(), '0');
    await page.locator('#toggle-inference').click();
    const mapPause = page.locator('#map-pause');
    assert.equal(await mapPause.innerText(), '继续');
    await mapPause.click();
    await page.waitForFunction(() => document.getElementById('replay-seek').valueAsNumber > 0);
    await mapPause.click();
    await page.locator('#toggle-inference').click();
    assert.equal(await pause.innerText(), '继续');
    await page.locator('#show-final-result').click();
    await page.locator('#replay-result').waitFor();
    await seek.press('Home');
    await page.locator('#replay-result').waitFor({state:'hidden'});
    assert.equal(await pause.innerText(), '继续');
    await page.locator('#show-final-result').click();
    const launch = page.locator('#replay-result #open-studio');
    await launch.waitFor();
    await launch.evaluate(el => Promise.all(el.parentElement.getAnimations().map(a => a.finished)));
    await shot('result');
    const initial = await studioCall('read', () => launch.click());
    assert.equal(initial.deployments.length, 1);
    await page.locator('#rs-lanes .rs-lane button').waitFor();
    assert.equal(await page.locator('#studio').getAttribute('aria-label'), '回放工作室');
    assert.equal(await page.locator('#rs-tabs [data-tab=orders]').innerText(), '指令');
    await shot('studio');
    await page.locator('#rs-play').click();
    await page.waitForFunction(() => document.getElementById('rs-seek').valueAsNumber > 0);
    await page.locator('#rs-play').click();
    await page.locator('#rs-seek').press('End');
    assert.equal(Number(await page.inputValue('#rs-seek')), initial.result.finalTick);
    await page.locator('#rs-seek').press('Home');
    assert.equal(await page.inputValue('#rs-seek'), '0');
    await page.locator('#rs-compare').click();
    const copy = await studioCall('read', () => page.locator('#rs-popup .rs-copy').click());
    assert.equal(initial.result.stars, copy.result.stars);
    assert.equal(await page.locator('#studio.rs-dual .rs-lane').count(), 2);
    assert.equal(await page.locator('#rs-boards iframe').count(), 2);
    await page.locator('#rs-tabs [data-tab=orders]').click();
    await page.locator('#rs-details .rs-signal').first().click();
    await page.locator('#rs-seconds').fill('1.6');
    const edit = await studioCall('move', () => page.locator('.rs-edit .rs-cta').click());
    assert.equal(edit.deployments[0].tick, 100);
    assert.notEqual(edit.studioKey, initial.studioKey);
    const original = await studioCall('read', () => page.locator('#rs-undo').click());
    assert.deepEqual(original.deployments, initial.deployments);
    const redo = await studioCall('read', () => page.locator('#rs-redo').click());
    assert.deepEqual(redo.deployments, edit.deployments);
    await page.locator('#rs-view').click();
    await page.locator('#rs-next').click();
    await page.locator('#rs-prev').click();
    await shot('studio-dual');
    await page.locator('#rs-export').click();
    const [download] = await Promise.all([page.waitForEvent('download'),page.locator('#rs-popup button').filter({hasText:'JSON'}).last().click()]);
    const recording = JSON.parse(await fs.readFile(await download.path(),'utf8'));
    assert.equal(recording.build, '19.32.21');
    assert.equal(recording.document.cmd[0].c.base.t, 100);
    if (process.env.STUDIO_CHECK_DIR) await download.saveAs(process.env.STUDIO_CHECK_DIR + '/edited.recording.json');
    await page.locator('#rs-open').click();
    const imported = await studioCall('import', () => page.locator('#rs-popup input[type=file]').setInputFiles({
      name:'edited.recording.json', mimeType:'application/json', buffer:Buffer.from(JSON.stringify(recording)),
    }));
    assert.equal(imported.matchesRecording, true);
    assert.deepEqual(imported.deployments, edit.deployments);
    await page.locator('#rs-share').click();
    const shared = await studioCall('share', () => page.locator('#rs-popup .rs-cta').click());
    const link = new URL(await page.locator('#rs-popup input').inputValue());
    assert.equal(link.origin, base);
    assert.equal(new URLSearchParams(link.hash.slice(1)).get('studio'), shared.link);
    const revoke = await studioCall('revoke', () => page.locator('#rs-popup button').filter({hasText:'撤销上次的链接'}).click());
    assert.ok(revoke.revoked);
    await page.setViewportSize({width:390,height:844});
    await shot('studio-phone');
    assert.ok(await page.locator('#studio').evaluate(el => el.scrollWidth <= el.clientWidth+1));
    await page.locator('#rs-back').click();
    await page.setViewportSize({width:1440,height:900});
    await page.locator('#restore-village').click();
    await first.waitFor();
    assert.deepEqual(errors, []);
    console.log('Keyboard placement, pause, seek, dual comparison, edit, undo, redo, recording round trip, link revocation and narrow screen passed');
  } catch(error) {
    await shot('studio-error');
    console.error(errors, await page.locator('#rs-notice').allTextContents());
    throw error;
  } finally {
    await browser.close();
  }
}
main().catch(e=>{console.error(e);process.exitCode=1});
