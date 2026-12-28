// Browser regression for the 19.32.18 active crafted-defense season.
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const base = 'http://127.0.0.1:8795';
const choices = new Map([
  ['Inferno Candle', '地狱蜡烛'],
  ['Headhunter Tower', '英雄猎杀台'],
  ['Cake Thrower', '生日蛋糕'],
]);

async function main() {
  const browser = await chromium.launch({channel: 'chrome'});
  try {
    const page = await browser.newPage({viewport: {width: 1366, height: 900}});
    page.setDefaultTimeout(15000);
    const health = await page.request.get(base + '/health');
    assert.equal((await health.json()).build, 190032019);
    await page.goto(base + '/?lang=zh-CN');
    await page.waitForFunction(() => document.querySelector('#layout-select').title.includes('50 × 50'));

    // Pick the station by tile, independent of the height of the troop bar.
    // This viewport fits the 50 × 50 plan between the map toolbars.
    await page.locator('#composition-units button').first().waitFor();
    await page.locator('#view-plan').click();
    const point = await page.locator('#board').evaluate(board => {
      const top = document.querySelector('.map-toolbar').getBoundingClientRect().bottom + 4;
      const bottom = document.querySelector('.viewport-footer').getBoundingClientRect().top - 8;
      const bounds = board.getBoundingClientRect();
      const cell = (bottom - top) / 50;
      return { x: bounds.left + bounds.width / 2 - cell * .5, y: top + cell * 28.5 };
    });
    await page.mouse.click(point.x, point.y);
    const picker = page.locator('#defense-entity-414');
    await picker.waitFor();
    const actual = await picker.locator('option').evaluateAll(options => options.slice(1).map(option => option.value));
    assert.deepEqual(actual, [...choices.keys()]);

    for (const [id, label] of choices) {
      await picker.selectOption(id);
      await page.waitForFunction(expected => document.querySelector('#inspection-name').textContent === expected, label);
      assert.equal(await page.locator('#inspection-name').innerText(), label);
      assert.match(await page.locator('#inspection-details').innerText(), /外观阶段\s*4/);
      console.log(`${id} → ${label}`);
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
