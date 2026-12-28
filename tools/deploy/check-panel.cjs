// Opt-in smoke test with a running native viewer and panel. Does not install packages.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const base = `http://127.0.0.1:${Number(fs.readFileSync('.tools/deploy/panel.lock','utf8'))}`;

async function main() {
  const browser = await chromium.launch({channel:'chrome'});
  try {
    const page = await browser.newPage({viewport:{width:1250,height:900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.setDefaultTimeout(15000);
    const health = await page.request.get('http://127.0.0.1:8795/health');
    assert.equal((await health.json()).build,190032019);
    assert.equal((await page.request.post(base+'/deploy')).status(),403);
    await page.goto(base);
    await page.waitForSelector('#start:enabled');
    await page.click('#deploy');
    await page.click('#start');
    await page.waitForSelector('#status.done');
    assert.equal(await page.locator('li.done').count(),7);
    assert.match(await page.locator('#output').innerText(),/15 layouts/);
    assert.match(await (await page.request.get(base+'/log')).text(),/✓ OK/);
    const [viewer] = await Promise.all([page.waitForEvent('popup'),page.click('#open')]);
    await viewer.waitForFunction(() => document.querySelector('#layout-select')?.title.includes('50 × 50'));
    await viewer.close();
    await page.setViewportSize({width:375,height:812});
    for (const [lang,title] of [['fr','Déploiement'],['en','Deployment'],['zh-CN','部署中心']]) {
      await page.selectOption('#lang',lang);
      await page.reload();
      await page.waitForSelector('#status.done');
      assert.equal(await page.locator('html').getAttribute('lang'),lang);
      assert.equal(await page.locator('[data-key=title]').innerText(),title);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth));
    }
    await page.click('#export');
    assert.equal(await page.locator('li').count(),4);
    await page.click('#deploy');
    assert.deepEqual(errors,[]);
    console.log('Deployment, log, viewer, panel languages, narrow layout ✓');
  } finally { await browser.close(); }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
