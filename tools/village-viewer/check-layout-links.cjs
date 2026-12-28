// Run after either international launcher, with Chrome and Playwright installed.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const dataMode = process.argv.includes('--data');
const port = process.env.COCHELPER_TEST_PORT || (dataMode ? 8796 : 8795);
const base = `http://127.0.0.1:${port}`;
const known = 'TH19:HV:AAAAVwAAAAH9ssxtQwLJs4UGBw1hyx6N';
const custom = 'TH19:WB:' + 'B'.repeat(32);

async function main() {
  const browser = await chromium.launch({channel:'chrome'});
  try {
    const page = await browser.newPage({viewport:{width:1366,height:900}});
    page.setDefaultTimeout(12000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('request', r => { if (!r.url().startsWith(base + '/') && !r.url().startsWith('blob:')) errors.push(r.url()); });
    await page.goto(base+'/?lang=zh-CN');
    const status = page.locator('#layout-link-status');
    const title = page.locator('#view-title');
    const submit = async link => {
      await page.fill('#layout-link',link);
      await page.click('#layout-link-form button');
    };
    await page.locator('#view-subtitle').filter({hasText:'个物件'}).waitFor();
    assert.equal(await page.isVisible('#photo-start'), !dataMode);
    await page.click('#layout-link-panel summary');
    await submit(`https://link.clashofclans.com/en?action=OpenLayout&id=${encodeURIComponent(known)}`);
    await status.filter({hasText:'500 个物件'}).waitFor();
    assert.equal(await title.textContent(), 'th19-2f03efe41b696c5f');
    const [download] = await Promise.all([page.waitForEvent('download'), page.click('#export-snapshot')]);
    const saved = JSON.parse(await fs.readFile(await download.path(),'utf8'));
    assert.equal(saved.input.normalized_identifier,known);
    assert.equal(saved.village.layout.objects.length,500);
    await submit('https://example.org/?action=OpenLayout&id='+known);
    await status.filter({hasText:'请输入官方'}).waitFor();
    assert.ok(await page.isHidden('#game-layout'));
    assert.equal(await page.getAttribute('#game-layout','href'),null);
    await submit('clashofclans://action=OpenLayout&id='+encodeURIComponent(custom));
    await status.filter({hasText:'本地未收录'}).waitFor();
    assert.equal(await page.getAttribute('#game-layout','href'),'https://link.clashofclans.com/en?action=OpenLayout&id='+encodeURIComponent(custom));
    assert.equal(await title.textContent(),'th19-2f03efe41b696c5f');
    assert.ok(await page.isHidden('#export-snapshot'));
    async function upload(doc) {
      const [chooser] = await Promise.all([page.waitForEvent('filechooser'),page.click('#add-snapshot')]);
      await chooser.setFiles({name:'snapshot.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(doc))});
    }
    await upload(saved);
    await status.filter({hasText:'阵型 JSON 无效'}).waitFor();
    const sample = {layoutId:custom,objects:[{global_id:1000001,x:20,y:20},{global_id:1000004,x:4,y:4}]};
    await upload(sample);
    await status.filter({hasText:'WB · 2 个物件'}).waitFor();
    await page.setViewportSize({width:375,height:812});
    await page.reload();
    await page.locator('#view-subtitle').filter({hasText:'个物件'}).waitFor();
    if (await page.getAttribute('#toggle-village','aria-expanded') === 'false') await page.click('#toggle-village');
    await page.click('#layout-link-panel summary');
    await submit(custom);
    await status.filter({hasText:'WB · 2 个物件'}).waitFor();
    assert.ok(await page.locator('#layout-link-panel').evaluate(e => e.scrollWidth <= e.clientWidth+1));
    assert.deepEqual(errors,[]);
    console.log(`${port}: link → 500 objects → JSON; invalid and missing IDs, mismatch, compact JSON, cache and narrow screen OK`);
  } finally { await browser.close(); }
}
main().catch(e=>{console.error(e); process.exitCode=1;});
