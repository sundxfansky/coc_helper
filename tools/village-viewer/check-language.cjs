// Opt-in browser smoke test. Use a fresh profile against the running launcher.
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const dataMode = process.argv.includes('--data');
const base = 'http://127.0.0.1:' + (process.env.COCHELPER_TEST_PORT || (dataMode ? 8796 : 8795));
const headings = {en: 'Settings', fr: 'Réglages', 'zh-CN': '设置'};

async function main() {
  const browser = await chromium.launch({channel: 'chrome'});
  try {
    const page = await browser.newPage({viewport: {width: 1366, height: 900}});
    page.setDefaultTimeout(12000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const health = await page.request.get(base + '/health');
    assert.equal(health.status(), 200);
    const info = await health.json();
    if (dataMode) {
      assert.equal(info.intl.version, '19.32.18');
      assert.equal(info.intl.native, false);
    } else {
      assert.equal(info.build, 190032019);
      assert.equal(info.engine, 'libg');
    }

    async function verify(lang, response) {
      assert.equal(response.status(), 200);
      assert.equal(response.headers()['content-language'], lang, `Wrong server language at ${response.url()}`);
      assert.equal(await page.locator('html').getAttribute('lang'), lang);
      assert.equal(await page.locator('#open-settings').getAttribute('aria-label'), headings[lang]);
      console.log(`${response.url()} → ${headings[lang]}`);
    }

    async function switchTo(lang) {
      const path = new URL(page.url()).pathname;
      const current = await page.locator('html').getAttribute('lang');
      await page.locator('#open-settings').click();
      assert.equal(await page.locator('#settings-heading').innerText(), headings[current]);
      assert.equal(await page.locator('input[name=language]:checked').inputValue(), current);
      await page.locator(`.language-choices span[lang="${lang}"]`).click();
      const [response] = await Promise.all([
        page.waitForResponse(r => r.request().isNavigationRequest() && new URL(r.url()).searchParams.get('lang') === lang),
        page.locator('#settings-apply').click(),
      ]);
      await page.waitForURL(url => url.pathname === path && url.searchParams.get('lang') === lang);
      await verify(lang, response);
    }

    await verify('en', await page.goto(base + '/?lang=en'));
    await switchTo('zh-CN');
    await verify('zh-CN', await page.reload());
    await verify('zh-CN', await page.goto(base + '/')); // Saved preference, no query override.
    const editors = dataMode ? [['mac-edit', '/village-editor']] :
      [['mode-army', '/army-editor'], ['mode-villages', '/village-editor']];
    for (const [id, path] of editors) {
      const [response] = await Promise.all([
        page.waitForResponse(r => r.request().isNavigationRequest() && new URL(r.url()).pathname === path),
        page.locator('#' + id).click(),
      ]);
      await page.waitForURL(url => url.pathname === path);
      await verify('zh-CN', response);
      await switchTo('en');
      await switchTo('zh-CN');
    }
    await page.getByText('法师塔', {exact: true}).first().waitFor();
    await page.setViewportSize({width: 375, height: 812});
    await verify('zh-CN', await page.goto(base + '/'));
    await switchTo('fr');
    await switchTo('en');
    await switchTo('zh-CN');
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
